import { useCallback, useState } from 'react'
import RequirementsWorkspace from './RequirementsWorkspace'
import TestDesignWorkspace from './TestDesignWorkspace'
import TraceabilityWorkspace from './TraceabilityWorkspace'
import AutomationWorkspace from './AutomationWorkspace'
import QualityAnalyticsWorkspace from './QualityAnalyticsWorkspace'
import TestDocumentationWorkspace from './TestDocumentationWorkspace'
import LlmWorkspace from './LlmWorkspace'
import type { LlmSettings } from './llmApi'

export type WorkspaceFocus = { type: 'requirement' | 'criterion' | 'case', id: string }

export default function ProjectQualityWorkspace({ projectId }: { projectId: string }) {
  const [revision, setRevision] = useState(0)
  const [focus, setFocus] = useState<WorkspaceFocus>()
  const [llm, setLlm] = useState<LlmSettings>()
  const [llmRevision, setLlmRevision] = useState(0)
  const llmActivity = useCallback(() => setLlmRevision(value => value + 1), [])
  const clearFocus = useCallback(() => setFocus(undefined), [])
  const changed = useCallback(() => setRevision(value => value + 1), [])
  return <>
    <LlmWorkspace projectId={projectId} refreshKey={llmRevision} onSettings={setLlm}/>
    <RequirementsWorkspace projectId={projectId} onChange={changed}
      focusId={focus?.type === 'requirement' ? focus.id : undefined} onFocused={clearFocus}/>
    <TestDesignWorkspace projectId={projectId} refreshKey={revision} onChange={changed} llm={llm} onLlmActivity={llmActivity}
      focus={focus?.type === 'case' || focus?.type === 'criterion' ? focus : undefined} onFocused={clearFocus} onOpen={setFocus}/>
    <TraceabilityWorkspace projectId={projectId} refreshKey={revision} onOpen={setFocus}/>
    <AutomationWorkspace projectId={projectId} refreshKey={revision} onExecuted={changed} onOpen={setFocus}/>
    <QualityAnalyticsWorkspace projectId={projectId} refreshKey={revision} onOpen={setFocus} llm={llm} onLlmActivity={llmActivity}/>
    <TestDocumentationWorkspace projectId={projectId}/>
  </>
}
