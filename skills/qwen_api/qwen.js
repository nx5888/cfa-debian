#!/usr/bin/env node
/**
 * qwen.js — 零门槛千问调用（Node.js 版，绕开 QwenPaw Python 网络栈异常）
 *
 * 用法：
 *   node qwen.js "你的问题"
 *   node qwen.js -s "方案审查"   # 方案审查模式
 *   node qwen.js -c "代码"       # 代码审查模式
 *   node qwen.js -m flash "快速" # 指定模式
 */

const http = require('http');
const { hostname, port } = new URL(process.env.QWEN_API_URL || 'http://127.0.0.1:8080');
const API_KEY = process.env.QWEN_API_KEY || 'sk-pUaCtoMsnrSKLNa2Wlc4HKUw6wZ1WT0pnNct87M3FrSBXrQh';

// 跨厂商模型链（与 _qapi_config.py 同步 2026-06-01）
// DeepSeek 优先 → GLM → Kimi → Qwen，防单一厂商限流
const MODEL_CHAIN = {
  default: ['deepseek-v4-flash', 'GLM-5', 'Kimi-K2.6', 'Qwen3.5-Flash'],
  coder:   ['deepseek-v4-flash', 'Qwen3-Coder', 'GLM-5'],
  scheme:  ['deepseek-v4-pro', 'deepseek-v4-flash', 'GLM-5', 'Kimi-K2.6'],
  debug:   ['deepseek-v4-flash-think', 'deepseek-v4-pro', 'GLM-5'],
};

const SYSTEM_PROMPTS = {
  default: '你是一个有经验的软件工程师。请提供直接、简洁、有深度的回答。',
  coder:   '你是一个代码审查专家。仔细审查代码，找bug/性能/安全/边界问题，按严重程度排序。',
  scheme:  '你是一个架构评审专家。仔细审查方案，找盲点/风险/边界情况/资源消耗/可维护性问题。',
  debug:   '你是一个调试专家。分析错误信息和上下文，推断根因和修复方案。',
};

async function callQwen(prompt, mode = 'default', systemPrompt) {
  const chain = MODEL_CHAIN[mode] || MODEL_CHAIN.default;
  let fullPrompt = prompt;
  if (systemPrompt) fullPrompt = `[${systemPrompt}]\n${prompt}`;
  
  // max_tokens 大值会导致 deepseek 超时（实测 8192 超时，200 秒回）
  // 日常用 1024，审查用 2048 足够
  const maxTokens = mode === 'scheme' || mode === 'debug' ? 2048 : 1024;
  const body = JSON.stringify({
    model: '', // will be set per request
    messages: [{ role: 'user', content: fullPrompt }],
    max_tokens: maxTokens,
    temperature: 0.3,
  });

  for (const model of chain) {
    try {
      const result = await new Promise((resolve, reject) => {
        const req = http.request({
          hostname, port,
          path: '/v1/chat/completions',
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${API_KEY}`,
          },
          timeout: 60000,
        }, res => {
          let data = '';
          res.on('data', chunk => data += chunk);
          res.on('end', () => {
            try {
              const json = JSON.parse(data);
              resolve(json.choices?.[0]?.message?.content);
            } catch (e) {
              reject(new Error(`JSON parse error: ${data.slice(0,100)}`));
            }
          });
        });
        req.on('error', reject);
        req.on('timeout', () => { req.destroy(); reject(new Error('timeout')); });
        const b = JSON.parse(body);
        b.model = model;
        req.write(JSON.stringify(b));
        req.end();
      });
      if (result) return { model, content: result };
    } catch (e) {
      // try next model
    }
  }
  return { model: 'none', content: '[qwen error] 所有模型调用失败' };
}

// CLI
const args = process.argv.slice(2);
if (!args.length) {
  console.log('Usage: node qwen.js [-m mode] [-c|-s|-d] <prompt>');
  process.exit(1);
}

let mode = 'default';
let i = 0;
while (i < args.length) {
  if (args[i] === '-m' && i + 1 < args.length) {
    mode = args[i + 1];
    i += 2;
  } else if (['-c', '-s', '-d'].includes(args[i])) {
    const modeMap = { '-c': 'coder', '-s': 'scheme', '-d': 'debug' };
    mode = modeMap[args[i]];
    i++;
  } else {
    break;
  }
}

const prompt = args.slice(i).join(' ');
if (!prompt) {
  console.log('Error: 未提供提示词');
  process.exit(1);
}

const system = SYSTEM_PROMPTS[mode] || SYSTEM_PROMPTS.default;
callQwen(prompt, mode, system).then(r => {
  console.log(`[${r.model}]\n${r.content}`);
}).catch(e => console.error(e));
