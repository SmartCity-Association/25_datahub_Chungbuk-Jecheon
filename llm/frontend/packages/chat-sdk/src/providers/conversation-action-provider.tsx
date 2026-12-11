'use client'
// UI 상태관리를 위한 provider
import React, { createContext, useContext, useReducer, type PropsWithChildren } from 'react'

type State = {
  openPopoverId: string | null
  renameTarget: { id: string; name: string; sourceId: string } | null
  deleteTarget: { id: string; sourceId: string } | null
  currentConversationId: string | null
}

const initialState: State = {
  openPopoverId: null,
  renameTarget: null,
  deleteTarget: null,
  currentConversationId: null,
}

import { ConversationActionType } from '../enums/ui-statement-enum'

type Action =
  | { type: ConversationActionType.SetCurrentConversationID; id: string | null }
  | { type: ConversationActionType.OpenPopover; id: string }
  | { type: ConversationActionType.ClosePopover }
  | { type: ConversationActionType.SetRenameTarget; id: string; name: string; sourceId: string }
  | { type: ConversationActionType.SetDeleteTarget; id: string; sourceId: string }
  | { type: ConversationActionType.ClearTarget }

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case ConversationActionType.OpenPopover:
      return { ...state, openPopoverId: action.id }

    case ConversationActionType.ClosePopover:
      return { ...state, openPopoverId: null }

    case ConversationActionType.SetRenameTarget:
      return {
        ...state,
        renameTarget: { id: action.id, name: action.name, sourceId: action.sourceId },
        openPopoverId: null,
      }

    case ConversationActionType.SetDeleteTarget:
      return {
        ...state,
        deleteTarget: { id: action.id, sourceId: action.sourceId },
        openPopoverId: null,
      }

    case ConversationActionType.ClearTarget:
      return { ...state, renameTarget: null, deleteTarget: null }

    case ConversationActionType.SetCurrentConversationID:
      return { ...state, currentConversationId: action.id }

    default:
      return state
  }
}
type ContextValue = {
  state: State
  dispatch: React.Dispatch<Action>
}
const ConversationActionsContext = createContext<ContextValue>({
  state: initialState,
  dispatch: () => {},
})

export function ConversationActionsProvider({ children }: PropsWithChildren) {
  const [state, dispatch] = useReducer(reducer, initialState)
  return (
    <ConversationActionsContext.Provider value={{ state, dispatch }}>
      {children}
    </ConversationActionsContext.Provider>
  )
}

export function useConversationActions() {
  return useContext(ConversationActionsContext)
}
