// Deliberate local export only. No browser download, system capture, or user-tab access.
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {tool} from './together.mjs';

export function saveRecording(parts, file) {
  const last = parts.at(-1);
  if (!file || !last || last.state !== 'check_ends' || parts[0].startAt !== 0 ||
      parts.some(p => p.source !== last.source || p.duration !== last.duration ||
        !p.audible || !p.pcm.length || p.pcm.length % 4)) {
    throw Error('需要同一版本从头到尾的有效录音。');
  }
  const meta = parts.map(p => [p.startAt, p.pcm.length]);
  const script = fileURLToPath(new URL('./recording.py', import.meta.url));
  const result = spawnSync(tool('python'), ['-B','-X','utf8',script,file,
    String(last.duration),JSON.stringify(meta)], {
    input:Buffer.concat(parts.map(p=>p.pcm)), encoding:'utf8', windowsHide:true, timeout:60000
  });
  if (result.error) throw result.error;
  if (result.status !== 0) throw Error(result.stderr.trim() || '录音导出失败。');
  return JSON.parse(result.stdout);
}
