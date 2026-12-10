#!/usr/bin/env node
/**
 * 本地开发：一条命令同时起后端（aiohttp，8102）和前端（Vite，5173）。
 * 前端 dev server 把 /api 与 /health 代理到后端，所以浏览器只访问 5173 就行。
 *
 *   node scripts/dev.mjs          两个一起起
 *   node scripts/dev.mjs backend  只起后端
 *   node scripts/dev.mjs web      只起前端
 */
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import { existsSync } from 'node:fs'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const PY = process.env.PYTHON || (
  existsSync(join(ROOT, 'backend/.venv/Scripts/python.exe'))
    ? join(ROOT, 'backend/.venv/Scripts/python.exe')
    : existsSync(join(ROOT, 'backend/.venv/bin/python'))
      ? join(ROOT, 'backend/.venv/bin/python')
      : 'python'
)

const which = process.argv[2] || 'all'
const children = []

function run(name, cmd, args, cwd, color) {
  const proc = spawn(cmd, args, {
    cwd,
    stdio: ['ignore', 'pipe', 'pipe'],
    env: { ...process.env, PYTHONUNBUFFERED: '1' },
    shell: process.platform === 'win32',
  })
  const tag = `\x1b[${color}m[${name}]\x1b[0m `
  const pipe = (stream) => {
    stream.setEncoding('utf8')
    stream.on('data', (chunk) => {
      for (const line of chunk.split(/\r?\n/)) {
        if (line.trim()) console.log(tag + line)
      }
    })
  }
  pipe(proc.stdout)
  pipe(proc.stderr)
  proc.on('exit', (code) => console.log(`${tag}退出，code=${code}`))
  children.push(proc)
  return proc
}

const shutdown = () => {
  for (const child of children) {
    if (!child.killed) child.kill('SIGTERM')
  }
  process.exit(0)
}
process.on('SIGINT', shutdown)
process.on('SIGTERM', shutdown)

if (which === 'all' || which === 'backend') {
  run('api', PY, ['backend/app.py'], ROOT, '36')
}
if (which === 'all' || which === 'web') {
  run('web', process.platform === 'win32' ? 'npm.cmd' : 'npm',
    ['run', 'dev'], join(ROOT, 'frontend'), '35')
}
