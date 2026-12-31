/**
 * inbox/<slug>/ (brief.md + images/) → Sanity DRAFT project. Publish it in Studio when happy.
 * Usage: npm run publish:project -- inbox/<slug>     (or just <slug>)
 * Auth: `npx sanity login` (sanity exec --with-user-token) or SANITY_WRITE_TOKEN.
 * Never touches the live doc; an existing draft is backed up to .backups/ first.
 *
 * brief.md body: paragraphs before the first "## " become the Lead. Each "## Title" starts a
 * chapter; paragraphs and "- " bullets go into it, "> " is a quote, "![alt](images/x.jpg)" lines
 * become media (consecutive ones = a 2-column gallery). Text after media goes into a text box.
 */
import fs from 'node:fs'
import path from 'node:path'
import {randomUUID} from 'node:crypto'
import {createClient} from '@sanity/client'
import {getCliClient} from 'sanity/cli'
import {collectImages, loadEnv, readBrief} from '../tools/inbox.mjs'

loadEnv()
let dir = process.argv[2]
if (!dir) throw new Error('Usage: npm run publish:project -- inbox/<slug>')
if (!fs.existsSync(dir) && fs.existsSync(path.join('inbox', dir))) dir = path.join('inbox', dir)

const client = process.env.SANITY_WRITE_TOKEN
  ? createClient({projectId: 'sttir3vc', dataset: 'production', apiVersion: '2025-01-01', token: process.env.SANITY_WRITE_TOKEN, useCdn: false})
  : getCliClient({apiVersion: '2025-01-01'})

const {meta, body} = readBrief(dir)
const key = () => randomUUID().replace(/-/g, '').slice(0, 12)
const list = (v) => (Array.isArray(v) ? v.join(', ') : v || '')

const files = collectImages(dir)
const byName = new Map(files.map((f) => [path.basename(f), f]))
const refs = new Map()
async function asset(name) {
  const base = path.basename(name)
  if (refs.has(base)) return refs.get(base)
  const f = byName.get(base)
  if (!f) throw new Error(`brief.md references missing image: ${name}`)
  const a = await client.assets.upload('image', fs.createReadStream(f), {filename: base})
  process.stdout.write('.')
  refs.set(base, a._id)
  return a._id
}
const img = (ref) => ({_type: 'image', asset: {_type: 'reference', _ref: ref}})
const media = (ref, alt) => ({_type: 'cmsMediaItem', _key: key(), mediaType: 'image', image: img(ref), alt})
const span = (text) => ({_type: 'span', _key: key(), text, marks: []})
const block = (text, extra = {}) => ({_type: 'block', _key: key(), style: 'normal', markDefs: [], children: [span(text)], ...extra})

const lead = []
const story = []
let target = lead // where text goes right now
let inChapter = false
let para = []
let images = []
const pushText = (b) => {
  if (target === null) {
    target = []
    story.push({_type: 'projectTextBox', _key: key(), body: target})
  }
  target.push(b)
}
const flushPara = () => {
  const text = para.join(' ').trim()
  para = []
  if (text) pushText(block(text))
}
const flushImages = async () => {
  if (!images.length) return
  const items = []
  for (const [alt, src] of images) items.push(media(await asset(src), alt))
  images = []
  story.push(items.length === 1
    ? {_type: 'projectMedia', _key: key(), media: items[0]}
    : {_type: 'projectGallery', _key: key(), columns: 2, images: items})
  if (inChapter) target = null
}
for (const raw of body.replace(/<!--[\s\S]*?-->/g, '').split('\n')) {
  const line = raw.trim()
  const im = line.match(/^!\[(.*?)\]\((.+?)\)$/)
  if (im) { flushPara(); images.push([im[1] || meta.title, im[2]]); continue }
  if (images.length && line) await flushImages()
  if (!line) { flushPara(); continue }
  if (line.startsWith('## ')) {
    flushPara()
    target = []
    inChapter = true
    story.push({_type: 'projectChapter', _key: key(), title: line.slice(3).trim(), body: target})
  } else if (line.startsWith('> ')) {
    flushPara()
    story.push({_type: 'projectQuote', _key: key(), quote: [block(line.slice(2).trim())]})
    if (inChapter) target = null
  } else if (line.startsWith('- ')) {
    flushPara()
    pushText(block(line.slice(2).trim(), {listItem: 'bullet', level: 1}))
  } else para.push(line)
}
flushPara()
await flushImages()

const coverRef = await asset(files[Math.max(0, Number(meta.cover || 1) - 1)] ?? files[0])
console.log()

const draftId = `drafts.project-${meta.slug}`
const existing = await client.getDocument(draftId)
if (existing) {
  fs.mkdirSync('.backups', {recursive: true})
  fs.writeFileSync(`.backups/${draftId}.${Date.now()}.json`, JSON.stringify(existing, null, 2))
}
const live = await client.getDocument(`project-${meta.slug}`)

const doc = {
  _id: draftId,
  _type: 'project',
  title: live?.title ?? meta.title,
  slug: live?.slug ?? {_type: 'slug', current: meta.slug},
  subtitle: meta.subtitle,
  year: meta.year,
  coverImage: live?.coverImage ?? {...img(coverRef), alt: meta.title},
  heroImage: live?.heroImage ?? {_type: 'cmsMediaItem', mediaType: 'image', image: img(coverRef), alt: meta.title},
  ...(live?.orderRank ? {orderRank: live.orderRank} : {}),
  lead,
  details: [
    ['Type', meta.type], ['Duration', meta.duration], ['Key skills', list(meta.skills)],
    ['Size', meta.size], ['Material', list(meta.material)],
  ].map(([label, value]) => ({_type: 'detailLine', _key: key(), label, value: value || ''})),
  highlights: meta.highlights,
  story,
}

await client.createOrReplace(doc)
console.log(`Draft written: ${draftId} (${refs.size} images). Studio → Projects → "${doc.title}" → review → Publish.`)
