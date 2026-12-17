import test from 'node:test';
import {saveRecording} from '../scripts/recording.mjs';
import assert from 'node:assert/strict';
import {online,publicPage,missingAudio} from '../scripts/online.mjs';
test('only the public ID and Bilibili part may enter the isolated browser',()=>{
  assert.equal(publicPage('https://youtu.be/JLd09jmEAYA?t=4&list=private'),
    'https://www.youtube.com/watch?v=JLd09jmEAYA');
  assert.equal(publicPage('https://www.bilibili.com/video/BV1k8411H7TC/?p=2&other=value'),
    'https://www.bilibili.com/video/BV1k8411H7TC/?p=2');
  for(const url of ['http://youtu.be/JLd09jmEAYA','file:///tmp/x','https://www.youtube.com.evil/watch?v=JLd09jmEAYA',
    'https://invalid@www.youtube.com/watch?v=JLd09jmEAYA','https://www.youtube.com/watch?v=x',
    'https://www.bilibili.com/video/BV1k8411H7TC/?p=x'])
    assert.throws(()=>publicPage(url));
});
test('require artist, title, duration and a valid starting point before launching Chrome',async()=>{
  const song={url:'https://youtu.be/JLd09jmEAYA',seconds:240,title:'Open Arms',artist:'SZA'};
  for(const changed of [{artist:''},{title:''},{artist:' '},{title:'...'},{startAt:-1},{startAt:240},{seconds:NaN}]){
    await assert.rejects(online({...song,...changed}),/请提供|超出/);
  }
});
test('decoded playback and a resumed tail alone do not count as a whole track',()=>{
  assert.deepEqual(missingAudio([],239.621),[[0,239.621]]);
  assert.deepEqual(missingAudio([[113,142],[141,167],[164,193],[192,210.8],[210,239.621]],239.621),[[0,113]]);
});
test('replays and overlapping parts do not conceal gaps or a missing outro',()=>{
  const ranges=[[22,43],[0,23],[22,43],[43.1,55],[50,61]];
  assert.deepEqual(missingAudio(ranges,64),[[43,43.1],[61,64]]);
  assert.deepEqual(missingAudio([...ranges,[42,44],[60,64.05]],64),[]);
});

test('local export excludes previews, missing intros, mixed sources and unfinished players',()=>{
  const start={startAt:0,source:'song',duration:240,pcm:Buffer.alloc(80),audible:true,state:'check_ends'};
  for (const parts of [[],[{...start,startAt:50}],[{...start,audible:false}],
      [{...start,state:'playing'}],[start,{...start,source:'other'}]]) {
    assert.throws(()=>saveRecording(parts,'unused.wav'),/需要同一版本/);
  }
});
