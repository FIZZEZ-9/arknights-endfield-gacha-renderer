"""Optional EGL compute path for the damp stage. All GL calls run on one thread."""

from functools import lru_cache
import logging
from pathlib import Path

import cv2
import moderngl
import numpy as np

from .render import (
    FOOT_DEPTH, HEIGHT, SCREEN_BOTTOM, SCREEN_REFLECTION_BLUR_GROWTH,
    SHOE_REFLECTION_BLUR_GROWTH,
)


@lru_cache(maxsize=16)
def kernel(sigma):
    # OpenCV's automatic support for 32-bit float Gaussian kernels.
    size = round(sigma * 8 + 1) | 1
    weights = cv2.getGaussianKernel(size, sigma, cv2.CV_32F).ravel()[size // 2:]
    return np.pad(weights, (0, 57 - len(weights))).tobytes()


class FloorGPU:
    def __init__(self):
        ctx = moderngl.create_standalone_context(require=430, backend='egl')
        self.ctx = ctx
        self.textures = {}
        self.programs = {}
        self.size = None
        try:
            renderer = ctx.info['GL_RENDERER']
            if any(name in renderer.lower() for name in ('llvmpipe', 'softpipe', 'swrast')):
                raise RuntimeError(f'Software OpenGL device: {renderer}')
            source = Path(__file__).with_name('floor.glsl').read_text(encoding='utf-8')
            for name in ('TERRAIN', 'WARP', 'AREA', 'BLUR', 'RESOLVE', 'COMPOSE', 'BLOOM_X', 'BLOOM'):
                header = f'#version 430\n#define {name}\n#define FOOT {FOOT_DEPTH}\n'
                self.programs[name] = ctx.compute_shader(header + source)
            logging.getLogger(__name__).info('GPU stage enabled: %s', renderer)
        except Exception:
            self.close()
            raise

    def clear_textures(self):
        for texture in self.textures.values():
            texture.release()
        self.textures.clear()

    def close(self):
        self.clear_textures()
        for program in self.programs.values():
            program.release()
        self.ctx.release()

    def texture(self, name, size=None, dtype='f4', components=4):
        size = size or self.size
        key = name, size
        if key not in self.textures:
            texture = self.ctx.texture(size, components, dtype=dtype)
            texture.repeat_x = texture.repeat_y = False
            self.textures[key] = texture
        return self.textures[key]

    def dispatch(self, name, target, *inputs, **params):
        program = self.programs[name]
        for slot, texture in enumerate(inputs):
            texture.use(slot)
        for param, value in params.items():
            program[param].value = value
        target.bind_to_image(0, read=False, write=True)
        width, height = target.size
        program.run((width + 15) // 16, (height + 7) // 8)
        self.ctx.memory_barrier()
        return target

    def gradients(self, rng, step_x, step_y):
        # Match the three random lattices used by render.stage_noise exactly.
        width, height = self.size
        left = int(np.floor(-width / 2 / step_x))
        right = int(np.floor((width / 2 - 1) / step_x))
        bottom = int(np.floor((height - 1) / 2.45 * 1.38 / step_y))
        angles = rng.uniform(0, 2 * np.pi, (bottom + 2, right - left + 2)).astype(np.float32)
        tex = self.texture(step_x, angles.shape[::-1], components=2)
        tex.write(np.stack((np.cos(angles), np.sin(angles)), axis=-1))
        return tex

    def blur(self, source, target, sx, sy):
        temp = self.texture('scratch', source.size)
        program = self.programs['BLUR']
        for src, dst, axis, sigma in ((source, temp, (1, 0), sx), (temp, target, (0, 1), sy)):
            program['weights'].write(kernel(sigma))
            self.dispatch('BLUR', dst, src, axis=axis, radius=round(sigma * 8 + 1) // 2)
        return target

    def reflect(self, source, terrain, name, growth, contact):
        levels = []
        for radius in (2, 6, 15, 32, 60):
            scale = max(1, radius // 6)
            size = tuple(n // scale for n in self.size)
            small = source
            if scale > 1:
                small = self.dispatch('AREA', self.texture('area', size), source)
            levels.append(self.blur(small, self.texture(radius, size), radius / scale, .36 * radius / scale))
        return self.dispatch('RESOLVE', self.texture(name), source, *levels, terrain,
                             growth=growth, contact=contact, horizon=SCREEN_BOTTOM - HEIGHT / 2)

    def set_size(self, size):
        if size != self.size:
            self.clear_textures()
            self.size = size

    def bloom(self, base, glow, width):
        self.set_size((width, HEIGHT - SCREEN_BOTTOM))
        size = base.shape[1], base.shape[0]
        screen = self.texture('base', size, dtype='f1')
        screen.write(base)
        small = self.texture('glow', glow.shape[1::-1], dtype='f1')
        small.write(glow)
        horizontal = self.texture('horizontal', (size[0], glow.shape[0]))
        self.dispatch('BLOOM_X', horizontal, small)
        target = self.texture('lit', size, dtype='f1')
        return self.dispatch('BLOOM', target, horizontal, screen).read()

    def draw(self, screens, figures, seed):
        self.set_size((screens.shape[1], screens.shape[0]))
        display = self.texture('display', dtype='f1')
        shoes = self.texture('shoes', dtype='f1')
        display.write(screens)
        shoes.write(figures)
        rng = np.random.default_rng(seed)
        terrain = self.dispatch('TERRAIN', self.texture('terrain'), self.gradients(rng, 162, 12),
                                self.gradients(rng, 49, 3.6), self.gradients(rng, 9, 1.1))
        warped = self.dispatch('WARP', self.texture('warped'), display, terrain)
        screen = self.reflect(warped, terrain, 'screen', SCREEN_REFLECTION_BLUR_GROWTH, 0)
        feet = self.reflect(shoes, terrain, 'feet', SHOE_REFLECTION_BLUR_GROWTH, FOOT_DEPTH)
        broad = self.blur(screen, self.texture('broad'), 14, 4)
        output = self.texture('output', dtype='f1')
        self.programs['COMPOSE']['weights'].write(kernel(3.4))
        self.dispatch('COMPOSE', output, screen, feet, terrain, broad, shoes)
        return np.frombuffer(output.read(), np.uint8).reshape(screens.shape)
