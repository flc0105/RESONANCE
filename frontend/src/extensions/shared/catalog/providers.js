// Provider roles are part of the catalog API contract.
export const ProviderRole=Object.freeze({CORE:'core',SUPPLEMENTAL:'supplemental'})
export const isSupplemental=provider=>provider.role===ProviderRole.SUPPLEMENTAL
