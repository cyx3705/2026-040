/**
 * Deterministic 1080p 30fps CDP video renderer for b-Office/intro-video/scene.html.
 * Zero external npm dependencies (uses Node 24 built-in WebSocket & fetch + local Edge + ffmpeg).
 */

import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = path.resolve(import.meta.dirname);
const SCENE_URL = pathToFileURL(path.join(ROOT, 'scene.html')).href;
const COVER_URL = pathToFileURL(path.join(ROOT, 'cover.html')).href;
const TMP_DIR = path.join(ROOT, 'tmp');
const OUT_DIR = path.join(ROOT, 'output');
const KEYFRAME_DIR = path.join(TMP_DIR, 'keyframes');
const SEG_DIR = path.join(TMP_DIR, 'segments');
const SOUNDTRACK = path.join(TMP_DIR, 'soundtrack.wav');
const FINAL_MP4 = path.join(OUT_DIR, 'echo-intro.mp4');
const FINAL_COVER = path.join(OUT_DIR, 'echo-cover.png');

const EDGE_CANDIDATES = [
  process.env.ECHO_VIDEO_BROWSER,
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
].filter(Boolean);

function findBrowser() {
  for (const p of EDGE_CANDIDATES) {
    if (fs.existsSync(p)) return p;
  }
  throw new Error('Could not find Microsoft Edge or Chrome executable.');
}

function parseArgs(argv) {
  const opts = { keyframes: false, cover: false, workers: 4, fps: 30 };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--keyframes') opts.keyframes = true;
    else if (argv[i] === '--cover') opts.cover = true;
    else if (argv[i] === '--workers' && argv[i + 1]) opts.workers = Math.max(1, Number(argv[++i]));
    else if (argv[i] === '--fps' && argv[i + 1]) opts.fps = Math.max(1, Number(argv[++i]));
  }
  return opts;
}

class CDPClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.ready = new Promise((resolve, reject) => {
      this.ws.addEventListener('open', resolve);
      this.ws.addEventListener('error', reject);
    });
    this.ws.addEventListener('message', (ev) => {
      const msg = JSON.parse(String(ev.data));
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(`${msg.error.message} (${msg.error.code})`));
        else resolve(msg.result);
      }
    });
    this.ws.addEventListener('close', () => {
      for (const { reject } of this.pending.values()) {
        reject(new Error('CDP WebSocket closed unexpectedly'));
      }
      this.pending.clear();
    });
  }

  async connect() {
    await this.ready;
  }

  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  close() {
    try { this.ws.close(); } catch {}
  }
}

async function launchWorkerBrowser(browserPath, workerId, { url = SCENE_URL, requireRenderAt = true } = {}) {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), `echo-vid-w${workerId}-`));
  const proc = spawn(
    browserPath,
    [
      '--headless=new',
      '--disable-gpu',
      '--hide-scrollbars',
      '--mute-audio',
      '--no-first-run',
      '--no-default-browser-check',
      '--disable-extensions',
      '--disable-background-timer-throttling',
      '--disable-renderer-backgrounding',
      '--force-device-scale-factor=1',
      '--window-size=1920,1080',
      '--allow-file-access-from-files',
      '--remote-debugging-port=0',
      `--user-data-dir=${userDataDir}`,
      url,
    ],
    { stdio: ['ignore', 'ignore', 'pipe'] },
  );

  const debugPort = await new Promise((resolve, reject) => {
    let stderr = '';
    const timer = setTimeout(() => reject(new Error(`Edge launch timeout: ${stderr.slice(0, 400)}`)), 15000);
    proc.stderr.on('data', (chunk) => {
      stderr += chunk.toString();
      const m = stderr.match(/DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)\//);
      if (m) {
        clearTimeout(timer);
        resolve(Number(m[1]));
      }
    });
    proc.on('exit', (code) => {
      clearTimeout(timer);
      reject(new Error(`Edge exited prematurely with code ${code}: ${stderr.slice(0, 400)}`));
    });
  });

  const targetFile = path.basename(url);
  // Poll /json/list for the page target
  let wsUrl = null;
  for (let i = 0; i < 40; i++) {
    try {
      const targets = await (await fetch(`http://127.0.0.1:${debugPort}/json/list`)).json();
      const page = targets.find((t) => t.type === 'page' && t.url.includes(targetFile))
        || targets.find((t) => t.type === 'page');
      if (page?.webSocketDebuggerUrl) {
        wsUrl = page.webSocketDebuggerUrl;
        break;
      }
    } catch {}
    await new Promise((r) => setTimeout(r, 100));
  }
  if (!wsUrl) throw new Error('Could not find CDP page target webSocketDebuggerUrl');

  const cdp = new CDPClient(wsUrl);
  await cdp.connect();
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: 1920,
    height: 1080,
    deviceScaleFactor: 1,
    mobile: false,
  });

  if (workerId > 0 && workerId < 90) {
    await new Promise((r) => setTimeout(r, workerId * 250));
  }
  let info = null;
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    try {
      const evalRes = await cdp.send('Runtime.evaluate', {
        expression: `new Promise((resolve, reject) => {
          const check = () => {
            const ready = location.href.includes(${JSON.stringify(targetFile)}) && document.readyState === 'complete';
            const hasHook = ${requireRenderAt ? "typeof window.renderAt === 'function'" : 'true'};
            if (ready && hasHook) {
              document.fonts.ready.then(() => resolve({ duration: window.TOTAL_DURATION || 0, ok: true })).catch(reject);
            } else {
              setTimeout(check, 50);
            }
          };
          check();
        })`,
        awaitPromise: true,
        returnByValue: true,
      });
      if (evalRes?.result?.value?.ok) {
        info = evalRes.result.value;
        break;
      }
    } catch (e) {
      if (!String(e.message).includes('Execution context was destroyed')) throw e;
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  if (!info?.ok) throw new Error(`${targetFile} failed readiness check`);

  async function cleanup() {
    cdp.close();
    try { proc.kill('SIGKILL'); } catch {}
    await new Promise((r) => setTimeout(r, 250));
    try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {}
  }

  async function captureTime(t) {
    if (requireRenderAt) {
      await cdp.send('Runtime.evaluate', {
        expression: `window.renderAt(${t.toFixed(6)}); document.body.offsetHeight;`,
        returnByValue: true,
      });
    }
    const shot = await cdp.send('Page.captureScreenshot', {
      format: 'png',
      fromSurface: true,
    });
    return Buffer.from(shot.data, 'base64');
  }

  return { duration: info.duration, captureTime, cleanup };
}

async function renderKeyframes(browserPath) {
  fs.mkdirSync(KEYFRAME_DIR, { recursive: true });
  for (const f of fs.readdirSync(KEYFRAME_DIR)) {
    fs.unlinkSync(path.join(KEYFRAME_DIR, f));
  }

  const samples = [
    ['01_act1_hook', 4.8],
    ['02_act2_diag2_top20', 11.8],
    ['03_act2_diag2_pick_a', 15.2],
    ['04_act2_diag2_prefix_reuse', 19.6],
    ['05_act3_diag1_river', 27.0],
    ['06_act3_diag1_bank_fork', 31.2],
    ['07_act3_diag1_light_done', 38.5],
    ['08_act4_wide_echo', 43.2],
    ['09_act4_zoom_suggest', 48.0],
    ['10_act4_zoom_halfword', 52.8],
    ['11_act4_zoom_ctrl_ime', 58.0],
    ['12_act4_zoom_space_replace', 62.3],
    ['13_act5_zoom_click_learned', 73.1],
    ['14_act5_practice_words', 79.5],
    ['15_act6_web_popover', 84.5],
    ['16_act6_web_zoom_colormix', 90.0],
    ['17_act6_youtube_slots', 97.5],
    ['18_act6_net_share', 104.0],
    ['19_act7_stat_slam', 107.8],
    ['20_act7_outro', 110.0],
  ];

  const worker = await launchWorkerBrowser(browserPath, 0);
  const t0 = Date.now();
  try {
    for (const [name, t] of samples) {
      const png = await worker.captureTime(t);
      const outPath = path.join(KEYFRAME_DIR, `${name}_t${t.toFixed(1)}.png`);
      fs.writeFileSync(outPath, png);
      console.log(`Captured ${path.basename(outPath)} (${(png.length / 1024).toFixed(1)} KB)`);
    }
  } finally {
    await worker.cleanup();
  }
  console.log(`Keyframes done in ${((Date.now() - t0) / 1000).toFixed(2)}s`);
}

function runFfmpeg(args) {
  return new Promise((resolve, reject) => {
    const p = spawn('ffmpeg', args, { stdio: ['ignore', 'pipe', 'pipe'] });
    let err = '';
    p.stderr.on('data', (d) => { err += d.toString(); });
    p.on('close', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`ffmpeg failed (${code}): ${err.slice(-800)}`));
    });
  });
}

async function renderSegment(browserPath, workerId, startFrame, endFrame, fps, segPath, progressCb) {
  const worker = await launchWorkerBrowser(browserPath, workerId);
  const ff = spawn(
    'ffmpeg',
    [
      '-y',
      '-f', 'image2pipe',
      '-vcodec', 'png',
      '-framerate', String(fps),
      '-i', '-',
      '-c:v', 'libx264',
      '-preset', 'medium',
      '-crf', '18',
      '-pix_fmt', 'yuv420p',
      '-g', String(fps * 2),
      '-bf', '2',
      segPath,
    ],
    { stdio: ['pipe', 'ignore', 'pipe'] },
  );

  let ffErr = '';
  ff.stderr.on('data', (d) => { ffErr += d.toString(); });
  const ffDone = new Promise((resolve, reject) => {
    ff.on('close', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`ffmpeg worker ${workerId} exited ${code}: ${ffErr.slice(-800)}`));
    });
  });

  try {
    for (let f = startFrame; f < endFrame; f++) {
      const t = f / fps;
      const png = await worker.captureTime(t);
      const ok = ff.stdin.write(png);
      if (!ok) {
        await new Promise((r) => ff.stdin.once('drain', r));
      }
      if ((f - startFrame + 1) % 60 === 0 || f === endFrame - 1) {
        progressCb(workerId, f - startFrame + 1, endFrame - startFrame);
      }
    }
    ff.stdin.end();
    await ffDone;
  } finally {
    await worker.cleanup();
  }
}

async function renderFull(browserPath, opts) {
  if (!fs.existsSync(SOUNDTRACK)) {
    throw new Error(`Missing soundtrack: ${SOUNDTRACK}. Run compose_music.py first.`);
  }
  fs.mkdirSync(SEG_DIR, { recursive: true });
  fs.mkdirSync(OUT_DIR, { recursive: true });

  // Probe duration from scene.html first
  const probe = await launchWorkerBrowser(browserPath, 99);
  const duration = probe.duration;
  await probe.cleanup();

  const totalFrames = Math.round(duration * opts.fps);
  const workers = Math.min(opts.workers, totalFrames);
  const perWorker = Math.floor(totalFrames / workers);

  console.log(`Rendering ${totalFrames} frames (${duration.toFixed(2)}s @ ${opts.fps}fps) across ${workers} workers...`);
  const tStart = Date.now();
  const counts = new Array(workers).fill(0);
  const totals = new Array(workers).fill(0);

  const jobs = [];
  const segFiles = [];
  for (let w = 0; w < workers; w++) {
    const startFrame = w * perWorker;
    const endFrame = w === workers - 1 ? totalFrames : (w + 1) * perWorker;
    totals[w] = endFrame - startFrame;
    const segPath = path.join(SEG_DIR, `seg_${String(w).padStart(2, '0')}.mp4`);
    segFiles.push(segPath);
    jobs.push(renderSegment(browserPath, w, startFrame, endFrame, opts.fps, segPath, (id, done) => {
      counts[id] = done;
      const sum = counts.reduce((a, b) => a + b, 0);
      const pct = ((sum / totalFrames) * 100).toFixed(1);
      const elapsed = (Date.now() - tStart) / 1000;
      const eta = sum > 0 ? ((elapsed / sum) * (totalFrames - sum)).toFixed(0) : '?';
      console.log(`Progress: ${sum}/${totalFrames} (${pct}%) | elapsed=${elapsed.toFixed(1)}s | ETA=${eta}s`);
    }));
  }

  await Promise.all(jobs);

  const concatTxt = path.join(SEG_DIR, 'concat.txt');
  fs.writeFileSync(
    concatTxt,
    segFiles.map((f) => `file '${f.replace(/'/g, "'\\''")}'`).join('\n') + '\n',
    'utf8',
  );

  console.log('Concatenating segments and muxing soundtrack...');
  await runFfmpeg([
    '-y',
    '-f', 'concat',
    '-safe', '0',
    '-i', concatTxt,
    '-i', SOUNDTRACK,
    '-c:v', 'copy',
    '-c:a', 'aac',
    '-b:a', '192k',
    '-ar', '48000',
    '-shortest',
    '-movflags', '+faststart',
    FINAL_MP4,
  ]);

  console.log(`Done! Wrote ${FINAL_MP4} in ${((Date.now() - tStart) / 1000).toFixed(1)}s`);
}

async function renderCover(browserPath) {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const worker = await launchWorkerBrowser(browserPath, 0, { url: COVER_URL, requireRenderAt: false });
  try {
    const png = await worker.captureTime(0);
    fs.writeFileSync(FINAL_COVER, png);
    console.log(`Wrote ${FINAL_COVER} (${(png.length / 1024).toFixed(1)} KB)`);
  } finally {
    await worker.cleanup();
  }
}

const opts = parseArgs(process.argv.slice(2));
const browserPath = findBrowser();
if (opts.cover) {
  await renderCover(browserPath);
} else if (opts.keyframes) {
  await renderKeyframes(browserPath);
} else {
  await renderFull(browserPath, opts);
}
