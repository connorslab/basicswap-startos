import { backupGuide } from './actions'
import { sdk } from './sdk'

// The task refers to an action, so this runs after the actions are registered.
export const backupReminder = sdk.setupOnInit(async (effects, kind) => {
  if (kind !== 'install') return
  await sdk.action.createOwnTask(effects, backupGuide, 'important', {
    reason: 'Back up your wallets before you deposit any coins.',
  })
})
