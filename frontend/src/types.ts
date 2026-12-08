export interface User { id: string; username: string; display_name: string; is_admin: boolean }
export interface Agent {
  id: string; name: string; description: string; status: string; avatar: string
  created_at: string; updated_at?: string; sessions_count?: number
}
export interface RoleFile { file_type: string; content: string; version: number; operator?: string; created_at?: string }
export interface Provider {
  id: string; name: string; provider_type: string; api_key_masked: string; base_url: string
  available_models: string[]; embedding_models: string[]; status: string; last_error?: string
}
export interface ModelBinding { provider_id: string; provider_name?: string; model_name: string; temperature: number; max_tokens: number; top_p: number }
export interface Skill { id: string; name: string; description: string; version: string; source: string; instructions: string }
export interface SkillBinding { id: string; skill: Skill; enabled: boolean; bound_version: string }
export interface KnowledgeBase { id: string; name: string; description: string; embedding_provider_id?: string | null; embedding_model: string; document_count: number }
export interface Document { id: string; kb_id: string; filename: string; file_size: number; status: string; error_reason: string; chunk_count: number; embedding_backend: string }
export interface KBBinding { id: string; kb_id: string; kb_name: string; top_k: number; similarity_threshold: number }
export interface MemoryConfig { agent_scope_enabled: boolean; user_scope_enabled: boolean; session_scope_enabled: boolean; write_strategy: string }
export interface Memory { id: string; scope: string; user_id: string; session_id: string; content: string; source: string; created_at: string }
export interface FeishuBot { id: string; name: string; app_id: string; app_secret_masked: string; agent_id?: string | null; agent_name?: string; connection_mode: string; status: string; last_error?: string }
export interface Session {
  id: string; agent_id: string; agent_name?: string; user_id: string; title: string; source: string
  chat_type: string; external_chat_id?: string; status: string; message_count?: number
  created_at: string; last_message_at?: string
}
export interface ToolCall { id: string; name: string; arguments: Record<string, unknown>; status: string; duration_ms: number; hits?: number; error?: string; result?: string; sources?: Array<{ filename: string; kb_name: string; score: number }> }
export interface TokenUsage {
  input_tokens?: number; output_tokens?: number; streaming?: boolean; reasoning?: string
  timeline?: Array<{ type: string; text?: string; id?: string }>
  tool_calls?: ToolCall[]; knowledge?: Record<string, unknown>; knowledge_sources?: Array<{ filename: string; kb_name: string; score: number }>
}
export interface Message { id: string; session_id: string; role: string; content: string; attachments: Array<{ filename: string; size: number; url: string }>; token_usage: TokenUsage; created_at: string }
export interface Trace { id: string; session_id: string; engine: string; model_name: string; input_tokens: number; output_tokens: number; duration_ms: number; status: string; error_type: string; error_message: string; created_at: string }
export interface AgentDetail extends Agent {
  role_files: Record<string, RoleFile>; model: ModelBinding | null; skills: SkillBinding[]
  knowledge_bases: KBBinding[]; memory_config: MemoryConfig; feishu_bot: { id: string; name: string; status: string } | null
}
export interface Page<T> { items: T[]; total: number; page?: number; page_size?: number }
