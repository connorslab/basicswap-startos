import { buildManifest } from '@start9labs/start-sdk'
import { electrumDependencies } from './electrum'
import { actions } from './actions'
import { backupReminder } from './backupReminder'
import { interfaces, syncOrigins } from './interfaces'
import { manifest as definition } from './manifest'
import { sdk } from './sdk'
import { versionGraph } from './versions'

export { actions }
export { main } from './main'
export const manifest = buildManifest(versionGraph, definition)
const backups = sdk.setupBackups(async () => sdk.Backups.ofVolumes('main'))
export const createBackup = backups.createBackup
export const init = sdk.setupInit(
  backups.restoreInit,
  versionGraph,
  interfaces,
  electrumDependencies,
  actions,
  backupReminder,
  syncOrigins,
)
export const uninit = sdk.setupUninit(versionGraph)
