// Terminal bridge for environments where the persistent REPL cannot start Chrome.
// Never log the audio payload. Consume each framed response as an audio block.
import {playThrough} from './online.mjs';
import {tool} from './together.mjs';
import {createInterface} from 'node:readline';
import {execFileSync} from 'node:child_process';

const [url,title,artist,duration,offset='0']=process.argv.slice(2);
let session,read;
try {
  session=await playThrough({url,title,artist,seconds:Number(duration),startAt:Number(offset)});
  read=createInterface({input:process.stdin,terminal:false});
  const stop=()=>read.close();
  process.on('SIGTERM',stop);
  process.on('SIGINT',stop);
  const timeout=setTimeout(stop,(Number(duration)+600)*1000);
  timeout.unref();
  const status=()=>console.log(JSON.stringify(session.status()));
  status();
  for await (const command of read){
    if(command==='stop')break;
    if(command==='status'){status();continue;}
    if(command.startsWith('save ')){
      try { console.log(JSON.stringify(await session.save(command.slice(5).trim()))); }
      catch(e) { console.log(JSON.stringify({error:e.message})); }
      continue;
    }
    const match=/^hear ([\d.]+) ([\d.]+)$/.exec(command);
    if(!match){console.log('status | hear START END | save FILE.wav | stop');continue;}
    try {
      let info;
      await session.hear({
        write(x){info=JSON.stringify(x);},
        emitAudio(uri){
          const data=execFileSync(tool('ffmpeg'),['-nostdin','-v','error','-i','pipe:0','-ac','2',
            '-ar','44100','-b:a','192k','-f','mp3','pipe:1'],{
              input:Buffer.from(uri.split(',')[1],'base64'),maxBuffer:3000000,timeout:15000});
          console.log(info+'\nAUDIO_START'+data.toString('base64')+'AUDIO_END');
        }
      },Number(match[1]),Number(match[2]));
    }catch(e){console.log(JSON.stringify({error:e.message}));}
  }
}catch(e){
  console.log(JSON.stringify({state:'error',error:e.message.slice(0,420)}));
  process.exitCode=2;
}finally{
  // Breaking a readline iterator can leave a live TTY waiting for EOF.
  read?.close();
  process.stdin.pause();
  await session?.close();
}
