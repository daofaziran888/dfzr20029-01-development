import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { fileURLToPath, URL } from 'node:url'
import { transform } from 'esbuild'
import { defineConfig, type Plugin, type PreviewServer, type ViteDevServer } from 'vite'
import vue from '@vitejs/plugin-vue'

// 后端地址默认取本文件里写的端口，起服务时可以用 VITE_PROXY_TARGET 覆盖，
// 这样换端口调试或做启动探针时前端不用改代码。
const proxyTarget = process.env.VITE_PROXY_TARGET ?? 'http://127.0.0.1:8000'

const root = fileURLToPath(new URL('.', import.meta.url))
const deskDir = fileURLToPath(new URL('./public/desk', import.meta.url))
const releasesDir = fileURLToPath(new URL('./releases', import.meta.url))
const DESK_SCRIPTS = ['client.js', 'main.js']

// 旧工作台书签用的模块路径；命中后仍以原地址打开工作台，刷新不会跳回首页。
const MODULE_KEYS = [
  'source', 'crawl', 'inbox', 'model', 'predict', 'rule', 'alert', 'topic',
  'review', 'task', 'label', 'keyword', 'report', 'trend', 'feedback',
  'retrain', 'sensitive', 'compete', 'verify', 'dashboard',
]
const MODULE_PATH = new RegExp(`^/(${MODULE_KEYS.join('|')})(?:/|$)`)
const deskPath = (name: string) => `${deskDir}/${name}`
const readDesk = () => readFileSync(deskPath('index.html'))
const sha256 = (data: string | Buffer) => createHash('sha256').update(data).digest('hex')

type Asset = { path: string; sha256: string; bytes: number }

function asset(path: string, body: string | Buffer): Asset {
  return { path, sha256: sha256(body), bytes: Buffer.byteLength(body) }
}

// 入口脚本在源码里保持可读，响应时压成紧凑正文，冷启动预算只算实际字节。
async function servedScript(name: string, source = readFileSync(deskPath(name), 'utf8')) {
  return (await transform(source, { loader: 'js', minify: true, target: 'es2020' })).code
}

async function releaseRecord(workbench: { script?: string } = {}) {
  const deskAssets: Asset[] = [asset('/desk/index.html', readDesk())]
  for (const name of DESK_SCRIPTS) {
    deskAssets.push(asset(`/desk/${name}`, await servedScript(name)))
  }
  let workbenchAsset: Asset | undefined
  if (workbench.script) {
    workbenchAsset = asset(workbench.script, readFileSync(`${root}/dist${workbench.script}`))
  }
  // 一份发布记录：上线的入口文档、首次请求的脚本、实际受理端；
  // 回滚时按 sha256 核对浏览器实际取到的资源。受理站写在每条回执里。
  const record = {
    version: sha256(
      deskAssets.map((item) => `${item.path}:${item.sha256}`).join('\n') +
        (workbenchAsset ? `\n${workbenchAsset.path}:${workbenchAsset.sha256}` : ''),
    ),
    entry_document: '/',
    entry_document_bytes: Buffer.byteLength(readDesk()),
    first_script: '/desk/main.js',
    first_script_sha256: deskAssets.find((item) => item.path === '/desk/main.js')?.sha256,
    accepting_endpoint: '/api/triage/predict',
    receipt_sites: 'prediction_receipt.site / review_receipt.site',
    legacy_entry_document: '/desk/index.html',
    workbench_entry: '/workbench.html',
    workbench_script: workbenchAsset?.path,
    module_paths: MODULE_KEYS,
    assets: deskAssets,
    ...(workbenchAsset ? { workbench_asset: workbenchAsset } : {}),
  }
  return record
}

function saveRelease(record: { version: string }) {
  mkdirSync(releasesDir, { recursive: true })
  const file = `${releasesDir}/${record.version}.json`
  writeFileSync(file, JSON.stringify(record, null, 2))
  const versions = readdirSync(releasesDir)
    .filter((name) => name.endsWith('.json') && name !== 'index.json')
    .map((name) => name.replace('.json', ''))
    .sort()
  writeFileSync(
    `${releasesDir}/index.json`,
    JSON.stringify({ releases: versions, current: record.version }, null, 2),
  )
  return file
}

function readRelease(version: string) {
  const file = `${releasesDir}/${version}.json`
  return existsSync(file) ? readFileSync(file) : null
}

/** 根地址是轻量研判入口；旧模块书签仍打开完整工作台。 */
function deskEntryPlugin(): Plugin {
  let preview = false
  let workbenchDoc = readFileSync(`${root}/workbench.html`, 'utf8')
  let previewRecord: Awaited<ReturnType<typeof releaseRecord>> | null = null

  const send = (
    res: { setHeader: (k: string, v: string) => void; end: (b?: unknown) => void },
    type: string,
    body: string | Buffer,
    version: string,
  ) => {
    res.setHeader('Content-Type', type)
    res.setHeader('Cache-Control', 'no-cache')
    res.setHeader('X-Release-Entry', version)
    res.end(body)
  }

  const previewWorkbenchScript = () => {
    const built = existsSync(`${root}/dist/assets`)
      ? readdirSync(`${root}/dist/assets`).find((name) => /^workbench-.*\.js$/.test(name))
      : undefined
    return built ? `/assets/${built}` : undefined
  }

  const install = (server: ViteDevServer | PreviewServer) => {
    server.middlewares.use(async (req, res, next) => {
      const [path] = (req.url ?? '/').split('?')
      const record = previewRecord ?? (await releaseRecord({ script: previewWorkbenchScript() }))
      const releaseMatch = path.match(/^\/releases\/([0-9a-f]{64}|index)\.json$/)
      if (releaseMatch) {
        const body = releaseMatch[1] === 'index'
          ? (existsSync(`${releasesDir}/index.json`) && readFileSync(`${releasesDir}/index.json`)) || null
          : readRelease(releaseMatch[1])
        if (body) {
          send(res, 'application/json; charset=utf-8', body, record.version)
          return
        }
        res.statusCode = 404
        res.end()
        return
      }
      if (path === '/' || path === '/index.html' || path === '/desk' || path === '/desk/') {
        send(res, 'text/html; charset=utf-8', readDesk(), record.version)
        return
      }
      if (path === '/release.json') {
        send(res, 'application/json; charset=utf-8', JSON.stringify(record), record.version)
        return
      }
      if (!preview && DESK_SCRIPTS.some((name) => path === `/desk/${name}`)) {
        send(
          res,
          'text/javascript; charset=utf-8',
          await servedScript(path.replace('/desk/', '')),
          record.version,
        )
        return
      }
      if (MODULE_PATH.test(path)) {
        // 旧书签地址原样留在地址栏，只把文档换成工作台入口；
        // 刷新时仍然命中这里，不会退回轻量首页。
        send(res, 'text/html; charset=utf-8', workbenchDoc, record.version)
        return
      }
      next()
    })
  }

  return {
    name: 'desk-entry',
    configureServer(server) {
      install(server)
    },
    configurePreviewServer(server) {
      preview = true
      workbenchDoc = readFileSync(`${root}/dist/workbench.html`, 'utf8')
      const built = readdirSync(`${root}/dist/assets`).find((name) => /^workbench-.*\.js$/.test(name))
      void releaseRecord({ script: built ? `/assets/${built}` : undefined }).then((record) => {
        previewRecord = record
      })
      install(server)
    },
    async closeBundle() {
      // 生产构建：根地址落到轻量入口，工作台脚本留在独立入口，发布记录一并交付。
      for (const name of DESK_SCRIPTS) {
        writeFileSync(`${root}/dist/desk/${name}`, await servedScript(name))
      }
      workbenchDoc = readFileSync(`${root}/dist/workbench.html`, 'utf8')
      const built = readdirSync(`${root}/dist/assets`).find((name) => /^workbench-.*\.js$/.test(name))
      const record = await releaseRecord({ script: built ? `/assets/${built}` : undefined })
      writeFileSync(`${root}/dist/index.html`, readDesk())
      writeFileSync(`${root}/dist/release.json`, JSON.stringify(record, null, 2))
      saveRelease(record)
      mkdirSync(`${root}/dist/releases`, { recursive: true })
      for (const name of readdirSync(releasesDir)) {
        writeFileSync(`${root}/dist/releases/${name}`, readFileSync(`${releasesDir}/${name}`))
      }
    },
  }
}

export default defineConfig({
  plugins: [vue(), deskEntryPlugin()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    // 关掉自动打开页面：起服务时只打印地址，不拉起浏览器
    open: false,
    strictPort: false,
    proxy: {
      '/api': {
        target: proxyTarget,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    // 首页是 public/desk 的轻量入口，Vue 工作台只从 workbench.html 加载。
    rollupOptions: {
      input: { workbench: fileURLToPath(new URL('./workbench.html', import.meta.url)) },
    },
  },
})
