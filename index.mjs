import { spawn } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { dirname, isAbsolute, join, resolve } from 'node:path';
import { homedir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';

const root = dirname(fileURLToPath(import.meta.url));
const helper = join(root, 'bin', 'TokenGranary.exe');
let pending, observer, child;

function stop() {
  clearTimeout(pending);
  clearInterval(observer);
  child?.stdin?.end();
}

function applyScale(dir, scale) {
  if (!scale || typeof scale.revision !== 'string' || !/^[a-z0-9-]{1,64}$/i.test(scale.revision)) return;
  const { revision, pet, panel } = scale;
  if (!Number.isInteger(pet) || pet < 50 || pet > 200 || !Number.isInteger(panel) || panel < 75 || panel > 150) return;
  const temp = join(dir, 'scale-' + process.pid + '.tmp');
  writeFileSync(temp, JSON.stringify({ revision, pet, panel }));
  renameSync(temp, join(dir, 'scale.json'));
}

// A gateway can retain its final Bun host after the last plugin is removed.
function observe(dir, launch) {
  const file = join(process.env.XDG_CONFIG_HOME || join(homedir(), '.config'), 'magpie', 'plugins.json');
  let previous, registered = false;
  function sync() {
    try {
      const modified = statSync(file).mtimeMs;
      if (modified === previous) return;
      const { plugins } = JSON.parse(readFileSync(file, 'utf8'));
      const entry = plugins.find(({ spec }) => typeof spec === 'string' && (
        (isAbsolute(spec) && resolve(spec).toLowerCase() === root.toLowerCase()) ||
        /^(?:github:494325630-crypto[/]sherly-magpie-quota(?:#.*)?|magpie-token-granary(?:@.*)?)$/i.test(spec)
      ));
      if (!entry && !registered) return;
      previous = modified;
      registered = true;
      if (!entry || entry.off) { stop(); return; }
      applyScale(dir, entry.options?.scale);
      if (entry.options?.visible === false) child?.stdin?.end();
      else if (!child) launch();
    } catch (err) {
      if (registered && err.code === 'ENOENT') stop();
    }
  }
  observer = setInterval(sync, 1200);
  observer.unref();
  sync();
  return registered;
}

export default async function granary(input, options = {}) {
  if (process.platform !== 'win32' || process.env.TOKEN_GRANARY_CHILD === '1') return {};
  stop();
  if (!existsSync(helper)) throw new Error('Token 粮仓缺少 bin/TokenGranary.exe，请重新安装完整插件');
  // Short-lived CLI hosts should not start a desktop window.
  pending = setTimeout(() => {
    try {
      const env = { ...process.env, TOKEN_GRANARY_CHILD: '1' };
      delete env.MAGPIE_KEY;
      delete env.MAGPIE_LOCAL_KEY;
      const dir = isAbsolute(env.TOKEN_GRANARY_STATE || '') ? env.TOKEN_GRANARY_STATE : join(env.LOCALAPPDATA, 'TokenGranary');
      mkdirSync(dir, { recursive: true });
      if (!env.TOKEN_GRANARY_CLI && isAbsolute(env.MAGPIE_EXE || '')) {
        const cli = join(dirname(env.MAGPIE_EXE), 'magpie.com');
        if (existsSync(cli)) env.TOKEN_GRANARY_CLI = cli;
      }
      function launch() {
        // Run a copy so Windows can replace the installed package while updating.
        const sha = path => createHash('sha256').update(readFileSync(path)).digest('hex');
        const digest = sha(helper);
        const exe = join(dir, 'TokenGranary-' + digest.slice(0, 12) + '.exe');
        if (!existsSync(exe) || sha(exe) !== digest) {
          const temp = exe + '.' + process.pid + '.tmp';
          copyFileSync(helper, temp);
          renameSync(temp, exe);
        }
        const proc = spawn(exe, ['--parent-pid', String(process.pid), '--stdin-eof-exit'], {
          cwd: dir, env, windowsHide: true, stdio: ['pipe', 'ignore', 'ignore']
        });
        child = proc;
        proc.stdin?.on('error', () => {});
        proc.on('error', err => console.error('[Token 粮仓] 启动失败', err.code));
        proc.on('exit', () => { if (child === proc) child = undefined; });
      }
      if (!observe(dir, launch) && options?.visible !== false) {
        applyScale(dir, options?.scale);
        launch();
      }
    } catch (err) {
      console.error('[Token 粮仓] 无法加载桌宠', err.code);
    }
  }, 1800);
  pending.unref();
  return {};
}
