// The standalone Xiguan preview uses the same autoplay and mute rules as the site.
import { attachDualMusic } from './scene_music.js';

export function attachMusic(button, level) {
  return attachDualMusic(button, level, {
    baietan: { title: '西关叹茶', uri: button.dataset.track },
  }, 'baietan');
}
