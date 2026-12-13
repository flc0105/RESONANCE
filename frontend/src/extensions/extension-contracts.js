import contract from '../../../contracts/extensions.json' with {type:'json'}

// Shared mount and settings identifiers; consumers never concatenate operation names.
export const Mount=Object.freeze(contract.mounts)
export const SettingsAction=Object.freeze(contract.settingsActions)
export const metadataFieldMount=action=>`album.meta.${action}`
