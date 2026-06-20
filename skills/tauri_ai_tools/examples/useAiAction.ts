/**
 * Tauri AI Tools — 前端 AI Action Hook + 状态同步
 * =============================================
 * 
 * 将此文件复制到你的 React/TypeScript 项目中使用。
 * 
 * 用法：
 *   import { useAiAction } from './useAiAction';
 *   import { sendWsMessage } from './api';
 * 
 *   // 注册所有 AI 可操作的前端状态/动作
 *   const { handleAIAction } = useAiAction({
 *     switch_view:      (p) => setCurrentView(p.view),
 *     open_settings:    ()  => setShowSettings(true),
 *     close_settings:   ()  => setShowSettings(false),
 *     set_dark_mode:    (p) => setDarkMode(p.enabled),
 *     // ... 在此添加所有操作
 *   });
 * 
 *   // 在 WS handler 中连接
 *   useEffect(() => {
 *     const unsub = connectWebSocket((msg) => {
 *       if (msg.type === 'AI_ACTION') {
 *         handleAIAction(msg.action, msg.params || {});
 *       }
 *     });
 *     return unsub;
 *   }, [handleAIAction]);
 */

import { useEffect, useRef, useCallback } from 'react';

// ── 类型定义 ──

type ActionHandler = (params: Record<string, any>) => void;

/**
 * Action 注册表：{ action_name: handler_function }
 * 
 * handler 接收一个 params 对象，内容由 /api/ai/tools 中定义的 schema 决定。
 */
type ActionRegistry = Record<string, ActionHandler>;

/**
 * 前端状态快照：上报给后端 /api/ai/state 的数据
 * 
 * 在此定义所有 AI Agent 需要"看到"的当前界面状态。
 */
interface FrontendState {
  [key: string]: any;
  // 通用字段
  activeView?: string;
  status?: string;
  connectionStatus?: string;
  dataCount?: number;
}

// ── useAiAction Hook ──

/**
 * useAiAction — 注册并分发 AI 操作指令
 * 
 * @param registry  action_name → handler 的映射表
 * @returns { handleAIAction } 分发函数
 * 
 * 特性：
 * - 用 ref 存储 registry，避免 useEffect 闭包 stale closure
 * - handleAIAction 引用稳定（useCallback 无依赖）
 */
export function useAiAction(registry: ActionRegistry): {
  handleAIAction: (action: string, params: Record<string, any>) => void;
} {
  const registryRef = useRef<ActionRegistry>(registry);
  registryRef.current = registry;

  const handleAIAction = useCallback(
    (action: string, params: Record<string, any>) => {
      const handler = registryRef.current[action];
      if (handler) {
        console.log('[AI] Action:', action, params);
        handler(params);
      } else {
        console.warn('[AI] Unknown action:', action);
      }
    },
    []
  );

  return { handleAIAction };
}

// ── useStateSync Hook ──

/**
 * useStateSync — 前端状态自动上报
 * 
 * 定期（默认 2 秒）通过 sendFn 向后端推送当前状态快照。
 * AI Agent 通过 GET /api/ai/state 读取。
 * 
 * @param sendFn        发送函数，通常是 sendWsMessage
 * @param state         AI 需要看到的状态字典
 * @param intervalMs    上报间隔（毫秒），默认 2000
 * 
 * 用法：
 *   useStateSync(sendWsMessage, {
 *     activeView: currentView,
 *     selectedItem: selectedId,
 *     dataCount: items.length,
 *     status: connectionStatus,
 *   });
 * 
 * 注意：
 * - 使用 ref 保存 state，防止 effect 重新订阅
 * - 依赖数组为空（仅依赖 sendFn/intervalMs），性能最优
 */
export function useStateSync(
  sendFn: (cmd: string, payload?: Record<string, any>) => boolean,
  state: FrontendState,
  intervalMs: number = 2000
): void {
  const stateRef = useRef<FrontendState>(state);
  stateRef.current = state;

  useEffect(() => {
    const timer = setInterval(() => {
      sendFn('state_sync', { state: stateRef.current });
    }, intervalMs);
    return () => clearInterval(timer);
  }, [sendFn, intervalMs]);
}

// ── WS 连接 + AI 监听集成 Hook ──

interface WsConfig {
  /** 连接到后端的 WS URL */
  url?: string;
  /** 连接成功后发送的消息 */
  onOpenPayload?: Record<string, any>;
}

/**
 * useAiWebSocket — 集成的 WS 监听 + AI Action + 状态上报
 * 
 * 简化版：一步完成 WS 连接、AI Action 分发、状态上报。
 * 
 * 用法：
 *   useAiWebSocket(
 *     sendWsMessage,
 *     {
 *       switch_view: (p) => setCurrentView(p.view),
 *       open_settings: () => setShowSettings(true),
 *       toggle_dark_mode: () => setDarkMode(v => !v),
 *     },
 *     {
 *       activeView: currentView,
 *       dataCount: items.length,
 *     }
 *   );
 */
export function useAiWebSocket(
  sendFn: (cmd: string, payload?: any) => boolean,
  actionRegistry: ActionRegistry,
  watchState: FrontendState,
  wsConfig?: WsConfig
): { handleAIAction: (action: string, params: any) => void } {
  const { handleAIAction } = useAiAction(actionRegistry);
  const stateRef = useRef(watchState);
  stateRef.current = watchState;

  // 状态上报
  useEffect(() => {
    const timer = setInterval(() => {
      sendFn('state_sync', { state: stateRef.current });
    }, 2000);
    return () => clearInterval(timer);
  }, [sendFn]);

  return { handleAIAction };
}
