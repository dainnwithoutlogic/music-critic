// Listen in a fresh, muted browser context. Only public playback, no user tabs or device access.
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join} from 'node:path';
import {Timeline,decode} from './mv-media.mjs';

function browserEngine(){
  const require=createRequire(import.meta.url);
  try { return require('playwright').chromium; }
  catch { return require(join(homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')).chromium; }
}

export function publicPage(value) {
  const u=new URL(value);
  if (u.protocol!=='https:' || u.username || u.password || u.port) throw Error('需要公开 HTTPS 播放页');
  if(['www.youtube.com','youtube.com','music.youtube.com','youtu.be'].includes(u.hostname)){
    const id=u.hostname==='youtu.be'?u.pathname.slice(1):u.pathname==='/watch'?u.searchParams.get('v'):'';
    if(id && /^[A-Za-z0-9_-]{11}$/.test(id))return 'https://www.youtube.com/watch?v='+id;
  }
  if(['www.bilibili.com','bilibili.com'].includes(u.hostname)){
    const m=u.pathname.match(/^\/video\/(BV[0-9A-Za-z]{10}|av[0-9]+)\/?$/);
    const p=u.searchParams.get('p')||'1';
    if(m && /^[1-9][0-9]*$/.test(p))return 'https://www.bilibili.com/video/'+m[1]+'/'+(p==='1'?'':'?p='+p);
  }
  throw Error('只接受已核实的 YouTube 或 B 站单曲公开播放页。');
}

// Report omitted intervals on the song clock, even after a restart or a replay.
// This tracks what was sent to the caller. It cannot certify that a model heard it.
export function missingAudio(ranges,duration) {
  const missing=[];
  let cursor=0;
  for(const [start,end] of [...ranges].sort((a,b)=>a[0]-b[0])){
    if(start>cursor)missing.push([cursor,Math.min(start,duration)]);
    cursor=Math.max(cursor,end);
    if(cursor>=duration)break;
  }
  if(cursor<duration)missing.push([cursor,duration]);
  return missing;
}

export async function online({url,seconds,title,artist,startAt=0}) {
  const target=publicPage(url);
  const norm=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  if(!norm(title||'') || !norm(artist||'') || !Number.isFinite(seconds) || seconds<1 || seconds>895)throw Error('请提供歌名、艺人和已核对的原曲秒数。');
  if(!Number.isFinite(startAt)||startAt<0||startAt>=seconds)throw Error('续听起点超出歌曲范围。');
  const browser=await browserEngine().launch({headless:true,channel:'chrome',
    args:['--mute-audio','--disable-background-networking']});
  const timeline=new Timeline();
  let decoder,closed=false,done=false,err,info,position=0,expires;
  const close=async()=>{clearTimeout(expires);closed=true;timeline.clear();await browser.close();await decoder?.destroy();};
  const status=()=>({source:target,...info,position,decoded:timeline.summary().seconds,
    audible:timeline.audible,state:closed?'closed':err?'error':done?'check_ends':'playing',error:err});
  try {
    const context=await browser.newContext({permissions:[],acceptDownloads:false});
    const page=await context.newPage();
    const address=startAt && target.includes('youtube.com/')?target+'&t='+Math.floor(startAt)+'s':target;
    const response=await page.goto(address,{waitUntil:'domcontentloaded',timeout:30000});
    if(!response?.ok())throw Error('播放页 HTTP '+response?.status());
    await page.waitForFunction(()=>document.querySelector('video')?.readyState>=2,null,{timeout:30000})
      .catch(async()=>{
        const visible=await page.locator('body').innerText({timeout:2000}).catch(()=>'');
        throw Error('公开播放页未就绪。'+visible.slice(0,145));
      });
    if(publicPage(page.url())!==target)throw Error('播放页已变更，停止。');
    const heading=await page.title();
    const channel=await page.locator('#owner #channel-name, .up-name').first().innerText({timeout:4500}).catch(()=>'');
    if(!norm(heading).includes(norm(title)) || !norm(heading+' '+channel).includes(norm(artist)))throw Error('标题或艺人不符，请核对播放页。'+heading+' / '+channel);
    const handle=await page.evaluateHandle(async ({expected,at})=>{
      const el=document.querySelector('video');
      if(!el||!el.captureStream||el.mediaKeys||!Number.isFinite(el.duration)||Math.abs(el.duration-expected)>3)
        throw Error('时长与原曲不符，或播放器不支持公开音频读取。');
      el.pause();
      if(Math.abs(el.currentTime-at)>.02 || el.seeking){
        el.currentTime=at;
        await new Promise((resolve,reject)=>{
          const t=setTimeout(()=>reject(Error('无法定位到开头')),6000);
          el.addEventListener('seeked',()=>{clearTimeout(t);resolve();},{once:true});
        });
      }
      if(Math.abs(el.currentTime-at)>.05)throw Error('未定位到指定时间。');
      const input=el.captureStream();
      const audio=input.getAudioTracks()[0];
      if(!audio || audio.readyState!=='live')throw Error('没有可用的公开音轨。');
      input.getVideoTracks().forEach(t=>t.stop());
      const rec=new MediaRecorder(new MediaStream([audio]),{mimeType:'audio/webm;codecs=opus',audioBitsPerSecond:192000});
      const queue=[];
      let ended=false,problem='',stopped=false;
      rec.ondataavailable=e=>{if(e.data.size)queue.push(e.data);};
      rec.onstop=()=>{stopped=true;};
      rec.onerror=()=>{problem='公开音轨不可读取。';};
      el.onencrypted=()=>{problem='受保护内容，停止。';};
      el.addEventListener('seeking',()=>{problem='播放进度发生跳转。';});
      el.addEventListener('ended',()=>{ended=true;if(rec.state==='recording')rec.stop();},{once:true});
      el.addEventListener('error',()=>{problem='网页播放中断。';});
      rec.start(1000);
      await el.play();
      const duration=el.duration;
      return {duration,async read(){
        if(el.mediaKeys || el.playbackRate!==1 || Math.abs(el.duration-duration)>.5)problem='播放源或速率变化。';
        const parts=queue.splice(0);
        const data=await Promise.all(parts.map(blob=>new Promise(resolve=>{
          const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.readAsDataURL(blob);
        })));
        return {position:el.currentTime,problem,complete:ended && stopped && !queue.length,data};
      }};
    },{expected:seconds,at:startAt});
    info={heading,channel,startAt,duration:await handle.evaluate(s=>s.duration)};
    decoder=decode(timeline,()=>{},s=>{err=s;},true);
    const start=Date.now();
    (async()=>{
      try{
        let advanced=start;
        while(!closed){
          await new Promise(resolve=>setTimeout(resolve,550));
          if(closed)break;
          const part=await handle.evaluate(s=>s.read());
          if(part.problem)throw Error(part.problem);
          if(part.position>position+.01)advanced=Date.now();
          // A late poll can contain several ordered recorder events. The element's
          // seeking event and the decoded sample count guard against actual jumps.
          if(part.position<position-1)throw Error('播放位置不连续：'+position+' / '+part.position+'，已接收 '+timeline.seconds+' 秒。');
          position=part.position;
          for(const chunk of part.data)await decoder.write(Buffer.from(chunk,'base64'));
          if(err)throw Error(err);
          if(timeline.seconds>8&&!timeline.audible)throw Error('未收到有效声音。');
          if(Date.now()-advanced>16000 || Date.now()-start>(seconds+45)*1000)throw Error('播放超时。');
          if(part.complete){
            if(!await decoder.finish()||!timeline.audible||Math.abs(timeline.seconds+startAt-info.duration)>1.5||
               Math.abs(position-info.duration)>1)throw Error('未完整接收首尾，请核实音源。');
            done=true;break;
          }
        }
      }catch(e){if(!closed){
        err=e.message;
        const visible=await page.locator('body').innerText({timeout:2500}).catch(()=>'');
        info.message=visible.slice(0,240);
      }}
      finally{
        await browser.close();
        await decoder.destroy();
        if(!closed){expires=setTimeout(close,600000);expires.unref();}
      }
    })();
    const hear=(repl,a,b)=>timeline.present(repl,a,b,0,()=>!closed,'AUDIO');
    // Only the isolated player's decoded sound. Never read OS or shared-tab audio here.
    const samples=()=>Buffer.concat(timeline.pcm.map(p=>p.buf),timeline.bytes);
    return {status,hear,close,samples};
  }catch(e){await close();throw e;}
}

// Only resume a transient player error that actually asks for a reload.
// Keep overlapping samples for ear checks, never reclassify a preview as a song.
export async function playThrough(options) {
  const parts=[], sent=[];
  let stopped=false, pending=false, failure='';
  async function open(startAt){
    pending=true;
    try {
      const part=await online({...options,startAt});
      if(stopped)await part.close();
      else parts.push(part);
    } catch(e) {failure=e.message;}
    finally {pending=false;}
  }
  await open(options.startAt ?? 0);
  if(!parts.length)throw Error(failure);
  const status=()=>{
    const list=parts.map(p=>p.status());
    const last=list.at(-1);
    // A player error must be classified by the timer before the CLI can stop.
    const state=stopped?'closed':failure?'error':pending||last.state==='error'?'resuming':last.state;
    const unsent=missingAudio(sent,last.duration);
    return {state,error:failure||last.error,source:last.source,heading:last.heading,channel:last.channel,
      duration:last.duration,parts:list.map(p=>[p.startAt,+(p.startAt+p.decoded).toFixed(3)]),
      unsent,next:state==='check_ends'?(unsent.length?'核对未发送区间':'确认已听到全部片段，再核对首尾和版本'):undefined};
  };
  const ticker=setInterval(async()=>{
    if(stopped||pending||failure)return;
    const last=parts.at(-1).status();
    if(last.state!=='error')return;
    if(last.message===undefined)return;
    const transient=/请刷新或稍后重试|refresh.*try again|please try again later/i.test(last.message||'');
    if(!transient || last.decoded<20 || parts.length>=6 ||
       !last.audible || Math.abs(last.decoded+last.startAt-last.position)>3 ||
       /sign in to confirm|请登录以|付费|会员专享|受保护|unavailable in|地区限制/i.test(last.message||'')){
      failure=last.error;return;
    }
    await open(Math.floor(last.startAt+last.decoded)-4);
  },1500);
  ticker.unref();
  async function close(){stopped=true;clearInterval(ticker);await Promise.all(parts.map(p=>p.close()));}
  async function hear(repl,a,b){
    const part=parts.find(p=>{
      const s=p.status();
      return a>=s.startAt && b<=s.startAt+s.decoded+.0005;
    });
    if(!part)throw Error('请选择已接收的一个连续区间，跨段请分两次听取。');
    const offset=part.status().startAt;
    await part.hear({
      write:x=>repl.write({...x,clock:'track',start:a,end:b}),
      emitAudio:async x=>{
        await repl.emitAudio(x);
        sent.push([a,b]);
      }
    },a-offset,b-offset);
  }
  async function save(file){
    if(status().state!=='check_ends')throw Error('请等待整首播放结束，不能导出未完成的音轨。');
    const {saveRecording}=await import('./recording.mjs');
    return saveRecording(parts.map(p=>({...p.status(),pcm:p.samples()})),file);
  }
  return {status,hear,close,save};
}
