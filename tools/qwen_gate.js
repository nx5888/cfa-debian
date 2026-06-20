/**
 * Qwen Gate — 代码编辑前强制闸门
 * 用法：
 *   node qwen_gate.js check <task_hash>     → 检查闸门是否开放，未开放则退出码非0
 *   node qwen_gate.js open <stage> <描述>    → 敲门（调千问）+ 开放闸门
 *
 * stage: start | midway | final （对应三次敲门）
 *
 * 设计原则：闸门状态写入 `_memory/_cache/QWEN_GATE.json`
 * 任何时候编辑代码前必须先 check，check 不通过必须先 open。
 */

const fs = require('fs');
const path = require('path');

const GATE_FILE = path.join(__dirname, '..', '_cache', 'QWEN_GATE.json');
const QWEN_SCRIPT = path.join(__dirname, '..', 'skills', 'qwen_api', 'qwen.js');
const SKILL_DIR = path.join(__dirname, '..', 'skills', 'qwen_api');

function readGate() {
  try {
    return JSON.parse(fs.readFileSync(GATE_FILE, 'utf-8'));
  } catch {
    return null;
  }
}

function writeGate(state) {
  fs.writeFileSync(GATE_FILE, JSON.stringify(state, null, 2), 'utf-8');
}

function hashTask(desc) {
  // 简单哈希：取前50字符 + 长度
  const s = desc.trim().slice(0, 50);
  return `${s.length}_${s.replace(/[^a-zA-Z0-9\u4e00-\u9fa5]/g, '_').slice(0, 30)}`;
}

const cmd = process.argv[2];

if (cmd === 'check') {
  const taskHash = process.argv[3] || '';
  const gate = readGate();
  if (!gate) {
    console.error('[QwenGate] ❌ 闸门文件不存在');
    process.exit(1);
  }
  if (!gate.current_task) {
    console.error('[QwenGate] ❌ 无当前任务，闸门未开放');
    process.exit(1);
  }
  if (taskHash && gate.task_hash !== taskHash) {
    console.error(`[QwenGate] ❌ 任务不匹配: 当前="${gate.current_task.slice(0, 30)}…", 期望="${taskHash}"`);
    process.exit(1);
  }
  if (!gate.stages.start) {
    console.error('[QwenGate] ❌ 未敲门（start），闸门关闭');
    process.exit(1);
  }
  const openStages = Object.entries(gate.stages).filter(([_, v]) => v).map(([k]) => k).join(',');
  console.log(`[QwenGate] ✅ 闸门开放 (${openStages}) | 任务: ${gate.current_task.slice(0, 40)}`);
  process.exit(0);
}

if (cmd === 'open') {
  const stage = process.argv[3]; // start | midway | final
  const description = process.argv.slice(4).join(' ') || '';

  if (!['start', 'midway', 'final'].includes(stage)) {
    console.error('[QwenGate] ❌ stage 必须是 start / midway / final');
    process.exit(1);
  }

  const taskHash = hashTask(description);

  // 调千问
  const stageLabels = { start: '① 方案审查', midway: '② 盲点检查', final: '③ 结论验证' };
  const qwenPrompt = stage === 'start'
    ? `(QwenGate 自动触发) 用户任务: ${description}。请先做方案分析，找出盲点和风险点，不要急着给代码。`
    : stage === 'midway'
    ? `(QwenGate 自动触发) 中途审查：我正在处理 "${description}"，目前发现XXX。有什么遗漏或盲点？`
    : `(QwenGate 自动触发) 交付前验证：处理完 "${description}"，准备交结论/代码。请审查是否有风险或遗漏。`;

  console.log(`[QwenGate] 🔔 敲门 (${stageLabels[stage]}): ${description.slice(0, 60)}`);

  const { execSync } = require('child_process');
  try {
    const result = execSync(
      `node "${path.join(SKILL_DIR, 'qwen.js')}" -s "${qwenPrompt.replace(/"/g, '\\"')}"`,
      { cwd: SKILL_DIR, timeout: 30000, encoding: 'utf-8' }
    );
    console.log(result);

    // 更新闸门状态
    const gate = readGate() || { stages: { start: false, midway: false, final: false } };
    gate.current_task = description;
    gate.task_hash = taskHash;
    gate.stages[stage] = true;
    gate.last_consultation = new Date().toISOString();
    writeGate(gate);

    console.log(`[QwenGate] ✅ 闸门已开放 (${stageLabels[stage]})`);
    process.exit(0);
  } catch (e) {
    // 千问不可用（超时/报错）
    console.error(`[QwenGate] ⚠️ 千问不可用: ${e.message}`);
    console.error('[QwenGate] ⚠️ 降级处理：手动开门');
    const gate = readGate() || { stages: { start: false, midway: false, final: false } };
    gate.current_task = description;
    gate.task_hash = taskHash;
    gate.stages[stage] = true;
    gate.last_consultation = 'qwen_unavailable';
    gate.fallback_note = `千问不可用，${stageLabels[stage]}未执行`;
    writeGate(gate);
    process.exit(0);
  }
}

if (cmd === 'status') {
  const gate = readGate();
  if (!gate || !gate.current_task) {
    console.log('[QwenGate] 闸门状态: 关闭（无任务）');
    process.exit(0);
  }
  console.log(`[QwenGate] 任务: ${gate.current_task.slice(0, 60)}`);
  console.log(`  start:  ${gate.stages.start ? '✅' : '❌'}`);
  console.log(`  midway: ${gate.stages.midway ? '✅' : '❌'}`);
  console.log(`  final:  ${gate.stages.final ? '✅' : '❌'}`);
  console.log(`  上次敲门: ${gate.last_consultation || '从未'}`);
  process.exit(0);
}

if (cmd === 'reset') {
  writeGate({
    current_task: '',
    task_hash: '',
    stages: { start: false, midway: false, final: false },
    last_consultation: null
  });
  console.log('[QwenGate] ✅ 闸门已重置');
  process.exit(0);
}

console.error(`用法:
  node qwen_gate.js check [task_hash]    — 检查闸门
  node qwen_gate.js open <stage> <描述>   — 敲门 + 开闸
  node qwen_gate.js status                — 查看闸门状态
  node qwen_gate.js reset                 — 重置闸门

stage: start | midway | final`);
process.exit(1);
