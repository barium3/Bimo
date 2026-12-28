"""A single optimization run. No external model or writer features."""
from pathlib import Path
import argparse
import time
import os
import signal
import json
import resource
import numpy as np
import torch
from corpus import Corpus, SEED
from bimo.model.network import Model
import plan

STOP = False


def stop(*_):
    global STOP
    STOP = True


def save(path, state):
    temp = path.with_suffix('.tmp')
    torch.save(state, temp)
    os.replace(temp, path)


def move(b, d):
    return {k: v.to(d) for k, v in b.items()}


def sync(d):
    if d == 'cuda':
        torch.cuda.synchronize()
    if d == 'mps':
        torch.mps.synchronize()


def memory(d):
    a = dict(rss_native=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if d == 'cuda':
        a.update(peak_alloc=torch.cuda.max_memory_allocated(),
                 peak_reserved=torch.cuda.max_memory_reserved())
    if d == 'mps':
        a['driver_allocated'] = torch.mps.driver_allocated_memory()
    return a


@torch.no_grad()
def evaluate(model, val, d, reps):
    model.eval()
    rng = np.random.default_rng(SEED)
    result = {}
    for g, c, size in [(1, 0, 64), (8, 0, 6), (8, 1, 6), (32, 1, 2), (128, 1, 1)]:
        metrics = []
        personal = []
        exchanged = []
        for _ in range(reps):
            raw = val.sample(rng, g, c, size)
            metrics.append(model.loss(move(raw, d))[1])
            raw = val.condition(raw, int(rng.integers(1 << 30)), mode='personal')
            personal.append(model.loss(move(raw, d))[1])
            groups = raw['group'].numpy()
            # Fixed distinct validation writers for the mismatch arm.
            ix = (groups+1) % len(np.unique(val.group))
            alt = ix[:, None]*256+np.arange(256)
            scores = rng.random(alt.shape)
            scores[(val.ref_label[alt][:, :, None] == raw['labels'].numpy()[:, None, :]).any(2)] = 2
            raw['ref'], raw['valid'] = val.refs(np.take_along_axis(
                alt, np.argpartition(scores, 7, axis=1)[:, :8], axis=1))
            exchanged.append(model.loss(move(raw, d))[1])
        for name, data in [('generic', metrics), ('own', personal), ('other', exchanged)]:
            result[f'{name}-{g}-{c}'] = torch.stack(data).mean(0).tolist()
    model.train()
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--device', default='cuda' if torch.cuda.is_available()
                   else 'mps' if torch.backends.mps.is_available() else 'cpu')
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--epochs', type=int, default=plan.EPOCHS)
    p.add_argument('--budget', type=int, default=12288)
    p.add_argument('--until', type=int, help='absolute step for a short local validation')
    p.add_argument('--val-every', type=int, default=4000)
    p.add_argument('--save-every', type=int, default=1000)
    p.add_argument('--reps', type=int, default=8)
    p.add_argument('--resume', action='store_true')
    p.add_argument('--stress', action='store_true')
    args = p.parse_args()
    d = args.device
    run = args.run
    run.mkdir(parents=True, exist_ok=True)
    last = run/'latest.pt'
    if last.exists() != args.resume:
        raise ValueError(
            'Use --resume only for an existing checkpoint, otherwise use an empty run directory')
    if args.budget < 1024 or args.epochs < 1:
        raise ValueError('invalid training limits')
    torch.manual_seed(SEED)
    torch.set_num_threads(6)
    if d == 'cuda':
        torch.backends.cuda.matmul.allow_tf32 = True
    amp = d == 'cuda' and torch.cuda.is_bf16_supported()
    tr, va = Corpus('train', args.data), Corpus('val', args.data)
    vocab = json.loads((args.data/'classes.json').read_text(encoding='utf8'))
    one = int(tr.off[-1])
    model = Model(len(vocab)).to(d)
    opt = torch.optim.AdamW(model.parameters(), lr=plan.PEAK, betas=(.9, .98), weight_decay=.01)
    cfg = dict(name='bimo-1', lr_plan=plan.config(args.epochs), epochs=args.epochs,
               budget=args.budget, seed=SEED, points_per_pass=one, numpy=str(np.__version__))
    start = skip = step = points = 0
    best = best_generic = float('inf')
    if args.resume:
        ck = torch.load(last, map_location='cpu', weights_only=True)
        assert ck['config'] == cfg
        model.load_state_dict(ck['model'])
        opt.load_state_dict(ck['optimizer'])
        start, skip, step, points, best = [ck[x] for x in ('epoch', 'skip', 'step', 'points', 'best')]
        best_generic = ck.get("best_generic", float("inf"))
        del ck

    def emit(**row):
        line = json.dumps(row, allow_nan=False)
        print(line, flush=True)
        with (run/'train.jsonl').open('a') as f:
            f.write(line+'\n')
    emit(config=cfg, resume=step, torch=str(torch.__version__), device=torch.cuda.get_device_name() if d == 'cuda' else d,
         bf16=amp, params=sum(v.numel() for v in model.parameters()))
    if args.until and args.until <= step:
        raise ValueError('--until already completed')
    if args.stress:
        for g in [1, 8, 32, 128]:
            ids = tr.sample(np.random.default_rng(SEED), g, g > 1, 1, True)['ids'].numpy()
            per = g*(int(tr.meta[ids, 3].max())+1)
            if per > args.budget:
                ids = next(x[:1, None] for group, x in tr.schedule(0, args.budget) if group == g)
                per = g*(int(tr.meta[ids[0, 0]:ids[0, 0]+g, 3].max())+1)
            b = move(tr.condition(tr.batch(g, np.repeat(ids[:, 0], max(
                1, min(256//g, args.budget//per)))), SEED, 'personal'), d)
            with torch.autocast('cuda', dtype=torch.bfloat16, enabled=amp):
                loss, _ = model.loss(b, paired=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            opt.zero_grad(set_to_none=True)
            emit(stress=list(b['hist'].shape), loss=float(loss.detach()), **memory(d))
            del b, loss
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    p0 = points
    t0 = time.monotonic()
    metrics = []
    for epoch in range(start, args.epochs):
        batches = tr.schedule(epoch, args.budget)
        emit(pass_number=epoch+1, batches=len(batches), skipped=skip)
        for j, (g, ids) in enumerate(batches):
            if j < skip:
                continue
            step += 1
            raw = tr.batch(g, ids, seed=SEED+step)
            raw = tr.condition(raw, step)
            points += int(raw['n'].sum())
            b = move(raw, d)
            pe = points/one
            lr = plan.rate(pe, args.epochs)
            opt.param_groups[0]['lr'] = lr
            opt.zero_grad(set_to_none=True)
            with torch.autocast('cuda', dtype=torch.bfloat16, enabled=amp):
                loss, vec = model.loss(b, paired=step % 8 == 0)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            opt.step()
            metrics.append(vec)
            end = j+1 == len(batches)
            if end:
                assert points == (epoch+1)*one
            paused = STOP or (args.until is not None and step >= args.until)
            if step % 100 == 0 or end or paused or step == 1:
                sync(d)
                elapsed = time.monotonic()-t0
                emit(step=step, passes=pe, points=points, lr=lr, losses=torch.stack(metrics).mean(0).tolist(),
                     seconds=elapsed, points_s=(points-p0)/elapsed, **memory(d))
                metrics = []
            scores = None
            better = better_generic = False
            if end or step % args.val_every == 0 or (paused and not STOP):
                stats = evaluate(model, va, d, args.reps)

                def avg(key):
                    return .5*stats[key+'-1-0'][0]+.125*sum(v[0] for k, v in stats.items() if k.startswith(key+'-') and k != key+'-1-0')
                generic, personal, other = map(avg, ['generic', 'own', 'other'])
                score = .6*generic+.4*personal
                scores = dict(eval_step=step, passes=pe, lr=lr, dev=score, generic=generic,
                              personal=personal, wrong_minus_own=other-personal)
                emit(**scores, by_window=stats)
                better_generic = generic < best_generic
                best_generic = min(generic, best_generic)
                better = score < best
                best = min(best, score)
            if better or better_generic or step == 100 or end or paused or step % args.save_every == 0:
                snap = dict(config=cfg, step=step, points=points, model=model.state_dict())
                if scores is not None:
                    snap['validation'] = scores
                if better:
                    save(run/'best-loss.pt', snap)
                if better_generic:
                    save(run/'best-generic.pt', snap)
                if end:
                    save(run/f'e{epoch+1:02}.pt', snap)
                save(last, dict(**snap, optimizer=opt.state_dict(), epoch=epoch+int(end),
                     skip=0 if end else j+1, best=best, best_generic=best_generic))
            if paused:
                emit(stopped=step, points=points)
                return
        skip = 0
    emit(finished=step, points=points)


if __name__ == '__main__':
    main()
