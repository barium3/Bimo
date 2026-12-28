/** Bimo browser SDK. All positions are raw model coordinates unless placed. */
export const VERSION: string
export const REVISION: string
export type Point = [x: number, y: number, strokeStart: 0 | 1]
export type Box = readonly [x: number, y: number, width: number, height: number]
export type Vector = readonly number[] | Float32Array
export type Style = 'default' | Vector
export type CacheMode = 'auto' | 'offline' | 'refresh' | 'off'
export type CacheScope = 'all' | 'assets' | 'index' | 'custom'
export interface CacheInfo {
  revision: string
  available: boolean
  assets: number
  assetBytes: number
  defaultReady: boolean
  customReady: boolean
  indexBytes: number
}
export interface CacheStats {
  revision: string
  mode: CacheMode
  available: boolean
  hits: number
  network: number
  stored: number
  warnings: string[]
}
export interface LoadOptions {
  assets?: string | URL
  workerURL?: string | URL
  /** Optional same-origin, pinned Bimo default projection. Never used for custom styles. */
  indexURL?: string | URL
  workers?: number
  cache?: CacheMode
  cacheStyles?: boolean
  /** RAM limit for cached projection pages only. 1–128 MiB, default 16. */
  indexMiB?: number
  onProgress?: (percent: number) => void
}
export interface LoadInfo {
  cache: CacheStats
  loadMs: number
  wasmBytes: number
  workers: number
  isolated: boolean
}
export interface Stats {
  elapsed: number
  prep: number
  first?: number
  rebuilt: boolean
  buildMode: 'worker' | 'inline' | null
  structural: boolean
  indexSource: 'none' | 'memory' | 'built' | 'indexeddb' | 'bundle'
  persisted: boolean
  /** Resident coefficients and style centers, not total browser RSS. */
  indexBytes: number
  pageReads: number
  pageHits: number
  cache: CacheStats
}
export interface ExploreOptions { seed?: number; amount?: number; origin?: Style }
export interface StyleSpace {
  resolve(value?: Style): number[]
  interpolate(a: Style, b: Style, t?: number): number[]
  mix(vectors: Style[], weights?: number[]): number[]
  distance(a: Style, b: Style): number
  random(options?: ExploreOptions): number[]
}
export interface Ink {
  ink: Point[]
  char?: string
  character?: string
  row?: number
  ids?: string
}
export interface Glyph extends Ink {
  char: string
  via: 'native' | 'structure' | 'compose'
  cap: boolean
  style: 'default' | 'custom'
  given?: number
  original?: string
  query?: string
  effective?: string
  named?: boolean
  stroke_code?: string
  root_lookup?: boolean
  strokes?: number
  layout?: string
  group?: string | number
  support?: number[]
  space?: 'layout'
  center?: [number, number]
  line?: number
  cell?: number
}
export type Align = 'start' | 'center' | 'end'
export type Direction = 'horizontal' | 'vertical' | 'vertical-lr'
export interface LayoutOptions {
  bounds?: Box | null
  fontSize?: number
  letterSpacing?: number
  lineSpacing?: number
  font_size?: number
  letter_spacing?: number
  line_spacing?: number
  direction?: Direction
  wrap?: boolean
  padding?: number
  align?: Align
  overflow?: 'error' | 'shrink'
}
export interface Page { glyphs: Glyph[]; frame: Box; stroke: number; factor: number }
export class Layout {
  constructor(options?: LayoutOptions)
  readonly bounds: Box | null
  readonly font_size: number
  readonly letter_spacing: number
  readonly line_spacing: number
  readonly direction: Direction
  readonly wrap: boolean
  readonly padding: number
  readonly align: Align
  readonly overflow: 'error' | 'shrink'
  place(rows: Glyph[], flow?: string): Page
}
export interface PrepareOptions { style?: Style; onStage?: (message: string) => void }
export interface WriteOptions extends LayoutOptions, PrepareOptions {
  onPoint?: (point: Point, index: number) => void
  compose?: boolean
  continuous?: boolean
  maxGlyphs?: number
  max_glyphs?: number
  mapPunctuation?: boolean
  map_punctuation?: boolean
  partial?: boolean
  prefix?: Result | InkRecord | Ink | Ink[] | Point[] | null
  layout?: LayoutOptions
}
export interface Metadata {
  flow: string
  text?: string
  version?: string
  model?: string
  style?: 'default' | 'custom'
  continuous?: boolean
  partial?: boolean
  unfinished?: boolean
  map_punctuation?: boolean
  prefix_units?: number
}
export type Warning = {code: 'point_limit' | 'no_new_motion' | 'unfinished'; unit: number}
  | {code: 'layout_shrunk'; factor: number}
export interface FitOptions { x?: number; y?: number; padding?: number; align?: Align }
export type Transform = ({op:'fit'; width:number; height:number} & FitOptions)
  | {op:'move'; x:number; y:number} | {op:'rotate' | 'scale'; value:number}
export interface InkRecord {
  schema_version: 1
  metadata: Metadata
  glyphs: Glyph[]
  vector: readonly number[]
  completed: boolean
  truncated: boolean
  warnings: Warning[]
  layout?: LayoutOptions | null
  transforms?: Transform[]
  frame?: Box
  bounds?: Box
  stroke_width?: number
  placed?: Glyph[]
}
export interface Result extends Array<Glyph> {
  readonly style: readonly number[]
  readonly metadata: Metadata
  readonly spec: Layout | null
  readonly steps: Transform[]
  readonly glyphs: Glyph[]
  readonly truncated: boolean
  readonly prefix: Ink[] | null
  readonly strokes: [number,number][][][]
  readonly completed: boolean
  readonly warnings: Warning[]
  readonly placed: Glyph[]
  readonly frame: Box
  readonly bounds: Box
  readonly size: [number,number]
  page(): Page
  layout(options?: LayoutOptions): Result
  transform(step: Transform): Result
  fit(width: number, height: number, options?: FitOptions): Result
  move(x?: number, y?: number): Result
  rotate(degrees: number): Result
  scale(factor: number): Result
  cut(fraction: number, unit?: number | {unit?: number}): Result
  append(text: string, options?: WriteOptions & {pen?: Bimo}): Promise<Result>
  toRecord(): InkRecord
  toJSONRecord(): string
  toSVG(options?: {replay?: boolean; color?: string}): string
  replay(options?: {color?: string}): string
}
export const Result: {
  new(rows: Glyph[], style: Vector, metadata?: Partial<Metadata>, pen?: Bimo, layout?: LayoutOptions | null, steps?: Transform[]): Result
  from(input: string | InkRecord, pen?: Bimo): Result
}
export type Token = {char: string; original?: string} | {raw: string}
export function tokenize(text: string, options?: {layout?: LayoutOptions | boolean | null; mapPunctuation?: boolean; maxGlyphs?: number; compose?: boolean}): {tokens: Token[]; flow: string}
export class Bimo {
  private constructor()
  static load(options?: LoadOptions): Promise<Bimo>
  static cacheInfo(): Promise<CacheInfo>
  static clearCache(options?: {scope?: CacheScope}): Promise<void>
  readonly info: LoadInfo
  readonly stats?: Stats
  readonly defaultStyle: readonly number[]
  readonly characters: readonly string[]
  readonly structural: readonly string[]
  readonly style: StyleSpace
  prepare(options?: PrepareOptions): Promise<Stats>
  getStyle(): number[]
  setStyle(style?: Style): this
  explore(options?: ExploreOptions): number[]
  write(text: string, options?: WriteOptions): Promise<Result>
  compose(text: string, options?: WriteOptions): Promise<Glyph>
  stream(text: string, options?: WriteOptions): AsyncGenerator<{point: Point; index: number},Result,void>
  cancel(): void
  close(): void
}
