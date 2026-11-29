#!/usr/bin/env node
import {createCipheriv, createHash, randomBytes} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {readFile, writeFile, access, realpath, mkdir, readdir, unlink} from 'node:fs/promises';
import {dirname, resolve, relative, sep, basename} from 'node:path';
import {parseArgs} from 'node:util';

const {values: args} = parseArgs({options:{
  html:{type:'string'}, 'site-base':{type:'string'}, public:{type:'string'}, card:{type:'string'},
}});
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const htmlEscape = str => str.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;').replaceAll('>','&gt;');
async function exists(path) {
  try { await access(path); return true; } catch (error) { if (error.code==='ENOENT') return false; throw error; }
}
function inside(path, directory) {
  const parts = relative(directory,path).split(sep);
  return parts[0] !== '..' && !relative(directory,path).startsWith(sep);
}
async function inGitDirectory(path) {
  for (;;) {
    if (await exists(resolve(path, '.git'))) return true;
    const up = dirname(path);
    if (up === path) return false;
    path = up;
  }
}
async function run() {
  if (!args.html || !args['site-base'] || !args.public || !args.card) {
    throw Error('Usage: node seal.mjs --html CANDIDATE/index.html --site-base https://host/subdir/ --public OUTPUT_DIR --card PRIVATE/host.html');
  }
  const baseUrl = new URL(args['site-base']);
  if (baseUrl.protocol !== 'https:' || baseUrl.search || baseUrl.hash || baseUrl.username ||
      baseUrl.password || !baseUrl.pathname.endsWith('/')) {
    throw Error('The site base must be a clean HTTPS directory URL ending in /');
  }
  const html = await readFile(args.html);
  const htmlDigest = sha(html);
  const text = html.toString('utf8');
  const config = text.match(/<script type="application\/json" id="inline-game-config">([\s\S]*?)<\/script>/);
  if (!config) throw Error('Candidate has no embedded game configuration');
  const {version, roster, characters} = JSON.parse(config[1]);
  const namedRoster = JSON.parse(await readFile(new URL('../roster.json',import.meta.url),'utf8'));
  const archive = text.match(/<script type="application\/json" id="fighter-archive-content">([\s\S]*?)<\/script>/);
  const fighters = archive && JSON.parse(archive[1]).fighters;
  const names = Object.entries(namedRoster);
  if (!Array.isArray(roster) || !Array.isArray(fighters) ||
      roster.length !== names.length || fighters.length !== names.length ||
      !names.every(([id,name]) => roster.includes(id) && characters?.[id]?.name === name &&
                                  fighters.some(f => f.id === id && f.name === name))) {
    throw Error('The selection screen and fighter archive must both use the T07 roster');
  }
  if (!/^\d+\.\d+\.\d+(?:-[\w.-]+)?\+[0-9a-f]{12}$/.test(version)) throw Error('Expected a content-addressed candidate');
  const manifestPath = resolve(dirname(args.html),'manifest.json');
  if (await exists(manifestPath)) {
    const manifest = JSON.parse(await readFile(manifestPath));
    if (manifest.version !== version || manifest.entry_sha256 !== htmlDigest) throw Error('Candidate manifest does not match its HTML');
  }
  const publicPath = resolve(args.public);
  const cardRequest = resolve(args.card);
  await mkdir(dirname(cardRequest), {recursive:true,mode:0o700});
  await mkdir(publicPath, {recursive:true});
  const hostDirectory = await realpath(publicPath);
  const card = resolve(await realpath(dirname(cardRequest)),basename(cardRequest));
  if (inside(card,hostDirectory) || await inGitDirectory(dirname(card))) {
    throw Error('Keep the private invitation card outside the hosting directory and all Git working trees');
  }
  if (await exists(card)) throw Error('The private invitation card already exists. Choose a new private output file.');
  if ((await readdir(hostDirectory)).length) throw Error('Use a new or empty hosting directory to retain previous invitations and exclude unrelated files');
  const key = randomBytes(32);
  const iv = randomBytes(12);
  const cipher = createCipheriv('aes-256-gcm', key, iv);
  const encrypted = Buffer.concat([iv,cipher.update(gzipSync(html,{level:9})), cipher.final(),cipher.getAuthTag()]);
  const blob = 'game-' + sha(encrypted).slice(0,20) + '.bin';
  const wrapper = await readFile(new URL('./wrapper.html',import.meta.url),'utf8');
  const landing = wrapper.replace('__RELEASE_METADATA__',JSON.stringify({blob,plainSha256:htmlDigest}));
  baseUrl.searchParams.set('mode','online');
  baseUrl.hash = 't=' + key.toString('base64url');
  const cardHtml = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="referrer" content="no-referrer"><title>二期房主入口</title></head><body><main><h1>二期房主入口</h1><p>构建 '+htmlEscape(version)+'</p><p><a href="'+htmlEscape(baseUrl.href)+'" rel="noreferrer">打开房主对战大厅</a></p><p>在大厅创建房间后，点击“复制邀请链接”，把完整链接发给本次试玩的另一位玩家。</p></main></body></html>\n';
  const created=[];
  async function writeNew(path,contents,mode) {
    await writeFile(path,contents,{flag:'wx',mode});
    created.push(path);
  }
  try {
    await writeNew(card,cardHtml,0o600);
    await writeNew(resolve(hostDirectory,blob),encrypted,0o644);
    await writeNew(resolve(hostDirectory,'index.html'),landing,0o644);
  } catch(error) {
    await Promise.allSettled(created.map(path=>unlink(path)));
    throw error;
  }
  console.log('Sealed '+version+'. Hosting files: 2. Private host card written separately.');
}
run().catch(error=>{
  // Do not print command arguments or stack traces, which might embed pasted invitations.
  const safe = String(error.message).replace(/#t=[^\s"']+/g,'[redacted]');
  console.error(safe);process.exitCode=1;
});
