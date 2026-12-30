import test from 'node:test';
import assert from 'node:assert/strict';
import { setImmediate as flush } from 'node:timers/promises';
import { attachDualMusic } from '../web/js/scene_music.js';

// Exercise both ways a browser can block autoplay without a sound device or network.
function player(t, policy = 'allow') {
  const requests = [];
  const pending = Promise.withResolvers();
  let starts = 0;
  const browser = globalThis.window = new EventTarget();
  globalThis.document = Object.assign(new EventTarget(), { hidden: false });
  t.after(() => { delete globalThis.window; delete globalThis.document; });
  t.mock.method(globalThis, 'fetch', async uri => {
    requests.push(uri);
    return new Response(new Uint8Array([1]));
  });
  browser.AudioContext = class {
    state = 'suspended';
    currentTime = 0;
    async resume() {
      if (policy === 'reject') throw new DOMException('blocked', 'NotAllowedError');
      if (policy === 'pending') await pending.promise;
      this.state = 'running';
    }
    async suspend() { this.state = 'suspended'; }
    async decodeAudioData() { return { duration: 48 }; }
    createGain() {
      const set = function (value) { this.value = value; };
      return { connect() {}, gain: { value: 0, setValueAtTime: set, linearRampToValueAtTime: set, cancelScheduledValues() {} } };
    }
    createBufferSource() { return { connect() {}, start() { starts++; } }; }
  };
  const button = Object.assign(new EventTarget(), {
    classList: { toggle() {} }, setAttribute() {}, contains(target) { return target === this; },
  });
  const level = Object.assign(new EventTarget(), { value: '70' });
  const music = attachDualMusic(button, level, {
    gz: { title: '珠江跳格', uri: './axis.mp3' },
    baietan: { title: '西关叹茶', uri: './west.mp3' },
  });
  return {
    music, requests, starts: () => starts, state: music.getAudioState,
    unlock(target = browser) {
      policy = 'allow';
      target.dispatchEvent(new Event('click'));
      pending.resolve();
    },
    button,
  };
}

test('music defaults on and an early tap unlocks audio without competing with the map', async t => {
  const p = player(t);
  assert.equal(p.state().enabled, true);
  assert.equal(p.state().contextState, 'uninitialized');
  p.unlock();
  await flush();
  assert.equal(p.state().contextState, 'running');
  assert.deepEqual(p.requests, []);
  p.music.start();
  p.music.start();
  await flush();
  assert.deepEqual(p.requests, ['./axis.mp3']);
  assert.equal(p.starts(), 1);
  assert.equal(p.state().audible, true);
});

for (const policy of ['pending', 'reject']) {
  test(`blocked autoplay (${policy}) starts exactly once on the first tap`, async t => {
    const p = player(t, policy);
    p.music.start();
    await flush();
    assert.equal(p.state().waitingForGesture, true);
    assert.equal(p.state().audible, false);
    p.unlock(policy === 'pending' ? window : p.button);
    await flush();
    assert.equal(p.state().waitingForGesture, false);
    assert.equal(p.state().audible, true);
    assert.equal(p.starts(), 1);
    assert.deepEqual(p.requests, ['./axis.mp3']);
  });
}

test('muting during blocked autoplay wins over a late resume and a scene switch', async t => {
  const p = player(t, 'pending');
  p.music.start();
  p.music.setEnabled(false);
  p.music.switchScene('baietan');
  p.unlock();
  await flush();
  assert.equal(p.state().enabled, false);
  assert.equal(p.state().contextState, 'suspended');
  assert.equal(p.starts(), 0);
  assert.deepEqual(p.requests, ['./axis.mp3']);
  p.music.setEnabled(true);
  await flush();
  assert.equal(p.starts(), 1);
  assert.equal(p.state().slots.baietan.playing, true);
  assert.deepEqual(p.requests, ['./axis.mp3', './west.mp3']);
});
