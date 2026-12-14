export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
  pages: number;
}

export interface User {
  id: number;
  username: string;
  display_name: string;
  role: string;
  is_active: boolean;
}

export interface Agent {
  id: number;
  agent_key: string;
  name: string;
  description: string;
  status: 'active' | 'inactive' | 'deleted';
  created_at: string;
  updated_at: string;
}

export interface RoleFile {
  file_type: string;
  content: string;
  version_count: number;
  updated_at: string;
}

export interface RoleVersion {
  id: number;
  version_number: number;
  content: string;
  author: string;
  note: string;
  created_at: string;
}

export type ModelCapability = 'llm' | 'embedding';

export interface ModelConfig {
  id: number;
  provider: 'ARK' | 'OpenAI';
  name: string;
  model_name: string;
  api_key_masked: string;
  base_url: string;
  embedding_model: string;
  capabilities: ModelCapability[];
  status: string;
  llm_status: string;
  embedding_status: string;
}

export interface AgentModelBinding {
  agent_id: number;
  model_id: number;
  temperature: number;
  max_tokens: number;
  top_p: number;
}

export interface Skill {
  id: number;
  name: string;
  description: string;
  version: string;
  latest_version: string;
  source_type: string;
  status: string;
  is_preset: boolean;
  requires_approval: boolean;
  install_url: string;
  file_path: string;
  source_dir: string;
  relative_dir: string;
  upgrade_available: boolean;
  created_at: string;
  updated_at: string;
}

export interface SkillDirectory {
  path: string;
  exists: boolean;
  discovered: number;
  accepted: number;
}

export interface SkillScan {
  directories: SkillDirectory[];
  total: number;
  existing_directories: number;
  skills: Skill[];
}

export interface SkillFile {
  path: string;
  size: number;
}

export interface SkillDetail extends Skill {
  skill_md: string;
  metadata: Record<string, unknown>;
  size: number;
  files: SkillFile[];
}

export interface KnowledgeBase {
  id: number;
  name: string;
  description: string;
  embedding_mode: string;
  embedding_model_id: number | null;
  chunk_size: number;
  overlap: number;
}

export interface KnowledgeDocument {
  id: number;
  filename: string;
  file_type: string;
  file_size: number;
  status: string;
  error: string;
  chunk_count: number;
}

export interface SearchResult {
  chunk_id: number;
  document_id: number;
  filename: string;
  content: string;
  score: number;
  vector_score: number;
  keyword_score: number;
}

export interface Memory {
  id: number;
  agent_id: number;
  scope: string;
  user_id: number | null;
  session_id: number | null;
  content: string;
  source: string;
  relevance_score: number;
  created_at: string;
}

export interface FeishuBot {
  id: number;
  name: string;
  app_id: string | null;
  app_secret_masked: string;
  has_user_access_token: boolean;
  user_authorization_status: string;
  user_access_token_expires_at: string | null;
  user_authorization_detail: string;
  binding_code: string | null;
  mode: string;
  agent_id: number | null;
  status: string;
}

export interface ChatSession {
  id: number;
  agent_id: number;
  user_id: number | null;
  title: string;
  status: string;
  source: string;
  external_id: string | null;
  created_at: string;
  updated_at: string;
  closed_at: string | null;
  session_key: string;
  agent_name: string;
  message_count: number;
  trace_count: number;
  tool_call_count: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  last_message_at: string | null;
}

export interface ChatMessage {
  id: number;
  session_id: number;
  role: string;
  content: string;
  status: string;
  message_id: string;
  parent_message_id: string | null;
  attachments: Array<Record<string, unknown>>;
  token_usage: Record<string, number>;
  created_at: string;
}

export interface ToolCall {
  id: number;
  trace_id: number;
  agent_id: number;
  session_id: number;
  tool_name: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  status: string;
  duration_ms: number;
  created_at: string;
}

export interface Trace {
  id: number;
  trace_key: string;
  agent_id: number;
  agent_name: string;
  session_id: number;
  session_key: string;
  message_id: string;
  status: string;
  error: string;
  duration_ms: number;
  events: Array<Record<string, unknown>>;
  tool_calls: ToolCall[];
  created_at: string;
}

export interface ConversationAuditEntry {
  trace_id: number;
  trace_key: string;
  agent_id: number;
  agent_name: string;
  session_id: number;
  session_key: string;
  session_title: string;
  session_source: string;
  message_id: string;
  status: string;
  error: string;
  duration_ms: number;
  events: Array<Record<string, unknown>>;
  user_message: ChatMessage | null;
  assistant_message: ChatMessage | null;
  tool_calls: ToolCall[];
  token_usage: Record<string, number>;
  created_at: string;
}

export interface ErrorStatistic {
  status_code: number;
  count: number;
  request_errors: number;
  server_errors: number;
  latest_path: string;
  latest_error_code: string;
  latest_at: string;
}

export interface AuditRecord {
  id: number;
  actor: string;
  action: string;
  object_type: string;
  object_id: string;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface RequestLog {
  id: number;
  method: string;
  path: string;
  status_code: number;
  duration_ms: number;
  request_summary: string;
  error_code: string;
  created_at: string;
}

export interface TokenUsage {
  id: number;
  agent_id: number;
  agent_name: string;
  model_id: number | null;
  model_name: string;
  session_id: number | null;
  session_key: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  created_at: string;
}
