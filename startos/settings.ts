import { randomUUID } from 'node:crypto'
import { mkdir, rename, rm, writeFile } from 'node:fs/promises'
import { sdk } from './sdk'

export async function writeSetting(
  name: 'allowed-origins' | 'xmr-endpoint',
  content: string,
) {
  const dir = sdk.volumes.main.subpath('orderbook')
  await mkdir(dir, { recursive: true, mode: 0o700 })
  const staging = `${dir}/.${name}-${randomUUID()}`
  try {
    await writeFile(staging, content + '\n', { mode: 0o644, flag: 'wx' })
    await rename(staging, `${dir}/${name}`)
  } finally {
    await rm(staging, { force: true })
  }
}
