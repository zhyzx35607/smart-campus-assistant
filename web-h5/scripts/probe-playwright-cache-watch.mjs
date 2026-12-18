import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises'
import { createServer as createNetServer } from 'node:net'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')

async function findFreePort() {
  const netServer = createNetServer()
  await new Promise((resolve) => netServer.listen(0, '127.0.0.1', resolve))
  const { port } = netServer.address()
  await new Promise((resolve, reject) => netServer.close((error) => error ? reject(error) : resolve()))
  return port
}

async function probeCacheWatch(ignored) {
  const root = await mkdtemp(join(projectRoot, '.vite-playwright-cache-watch-'))
  const cacheDirectory = join(root, '.playwright-cache')
  const probeFile = join(cacheDirectory, 'probe.bin')
  await mkdir(cacheDirectory)
  await writeFile(join(root, 'index.html'), '<!doctype html><html></html>')
  const server = await createServer({
    configFile: false,
    logLevel: 'silent',
    root,
    server: {
      host: '127.0.0.1',
      port: await findFreePort(),
      strictPort: true,
      watch: {
        ignored: ignored ? ['**/.playwright-cache/**'] : [],
      },
    },
  })

  try {
    const watcherReady = new Promise((resolve) => server.watcher.once('ready', resolve))
    await server.listen()
    await watcherReady
    const watchSetupDeadline = Date.now() + 5000
    const hasExpectedScan = () => {
      const watched = server.watcher.getWatched()
      const rootScanned = watched[root]?.includes('index.html')
      const cacheScanMatchesIgnore = ignored
        ? !Object.hasOwn(watched, cacheDirectory)
        : Object.hasOwn(watched, cacheDirectory)
      return rootScanned && cacheScanMatchesIgnore
    }
    while (!hasExpectedScan() && Date.now() < watchSetupDeadline) {
      await new Promise((resolve) => setTimeout(resolve, 50))
    }
    if (!hasExpectedScan()) {
      throw new Error(`Vite watcher did not finish its expected cache scan: ${root}`)
    }
    const observedEvent = new Promise((resolve) => {
      const timeout = setTimeout(() => resolve(false), 1500)
      server.watcher.on('add', (path) => {
        if (path === probeFile) {
          clearTimeout(timeout)
          resolve(true)
        }
      })
    })
    await writeFile(probeFile, 'probe')
    return await observedEvent
  } finally {
    await server.close()
    await rm(root, { recursive: true, force: true })
  }
}

const observedWithoutIgnore = await probeCacheWatch(false)
const observedWithIgnore = await probeCacheWatch(true)

console.log(`Vite without cache ignore: cache file add event ${observedWithoutIgnore ? 'observed' : 'not observed'}`)
console.log(`Vite with cache ignore: cache file add event ${observedWithIgnore ? 'observed' : 'not observed'}`)

if (!observedWithoutIgnore || observedWithIgnore) {
  process.exitCode = 1
}
