import demo from './demo/index.js'
import integrity from './integrity/index.js'
import mora from './mora/index.js'

// Built-in extensions explicitly contribute actions to named mount points.
const extensions=[demo,integrity,mora]

export function registeredActions(availableIds,mount){
  return extensions.filter(extension=>availableIds.includes(extension.id))
    .flatMap(extension=>extension.actions.filter(action=>action.mount===mount)
      .map(action=>({...action,key:`${extension.id}:${action.id}`})))
}
