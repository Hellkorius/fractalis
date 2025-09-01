from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Tuple


def available() -> bool:
    try:
        import moderngl  # type: ignore
        ctx = moderngl.create_standalone_context()
        ctx.release()
        return True
    except Exception:
        return False


FRAG_SRC = """
#version 330
uniform vec2 u_res;          // width, height
uniform vec2 u_center;       // complex plane center
uniform float u_scale;       // view width in complex plane
uniform int u_max_iter;      // iterations
uniform int u_kind;          // 0 = mandelbrot, 1 = julia
uniform vec2 u_c;            // julia parameter
uniform float u_phase;       // palette phase 0..1
uniform float u_rotate;      // rotation radians
uniform int u_sym;           // kaleidoscope folds (1=off)

// simple neon-like palette via cos palette
vec3 palette(float t) {
    float a = 0.5;
    float b = 0.5;
    float k = 6.2831853*(t + u_phase);
    return vec3(a + b*cos(k + 0.0), a + b*cos(k + 2.094), a + b*cos(k + 4.188));
}

// fold for kaleidoscope symmetry in N wedges
vec2 kaleidoscope(vec2 p, int folds){
    if(folds <= 1) return p;
    float angle = atan(p.y, p.x);
    float r = length(p);
    float w = 6.2831853/float(folds);
    angle = mod(angle, w);
    if(angle > w*0.5) angle = w - angle;
    return vec2(cos(angle), sin(angle)) * r;
}

float fractal(vec2 z0) {
    vec2 z = (u_kind == 0) ? vec2(0.0) : z0;
    vec2 c = (u_kind == 0) ? z0 : u_c;
    int i = 0;
    float escape = 4.0;
    for(i = 0; i < u_max_iter; ++i){
        // z = z^2 + c
        vec2 z2 = vec2(z.x*z.x - z.y*z.y, 2.0*z.x*z.y) + c;
        z = z2;
        if(dot(z,z) > escape) break;
    }
    if(i == u_max_iter) return 0.0;
    // smooth iteration count
    float m2 = dot(z,z);
    float mu = float(i) - log(log(max(1.0001, m2))/log(2.0))/log(2.0);
    return clamp(mu/float(u_max_iter), 0.0, 1.0);
}

void main(){
    vec2 uv = gl_FragCoord.xy / u_res;         // 0..1
    vec2 p = uv*2.0 - 1.0;                     // -1..1
    // rotate
    float cs = cos(u_rotate);
    float sn = sin(u_rotate);
    p = mat2(cs,-sn,sn,cs) * p;
    // kaleidoscope
    p = kaleidoscope(p, u_sym);
    // map to complex plane
    float aspect = u_res.x / u_res.y;
    float view_w = u_scale;
    float view_h = u_scale / aspect;
    vec2 z0 = vec2(u_center.x - view_w*0.5 + (p.x*0.5+0.5)*view_w,
                   u_center.y - view_h*0.5 + (p.y*0.5+0.5)*view_h);
    float t = fractal(z0);
    vec3 col = palette(t);
    gl_FragColor = vec4(col, 1.0);
}
"""


def render_frames_gl(out_dir: Path, width: int, height: int, frames: Iterable[Tuple[float, "FractalParams"]]) -> None:
    """
    Render frames to PPM using OpenGL (moderngl standalone context).
    """
    import moderngl  # type: ignore
    import struct

    out_dir.mkdir(parents=True, exist_ok=True)
    ctx = moderngl.create_standalone_context()
    prog = ctx.program(vertex_shader='''
        #version 330
        in vec2 in_vert;
        void main(){ gl_Position = vec4(in_vert, 0.0, 1.0); }
    ''', fragment_shader=FRAG_SRC)

    vbo = ctx.buffer(data=struct.pack('8f', -1.0, -1.0,  1.0, -1.0, -1.0, 1.0,  1.0, 1.0))
    vao = ctx.simple_vertex_array(prog, vbo, 'in_vert')
    fbo = ctx.simple_framebuffer((width, height))

    # Uniforms
    prog['u_res'].value = (float(width), float(height))
    prog['u_max_iter'].value = 300

    for idx, (phase, p) in enumerate(frames, start=1):
        fbo.use()
        prog['u_center'].value = (p.center_x, p.center_y)
        prog['u_scale'].value = p.scale
        prog['u_kind'].value = 0 if p.kind == 'mandelbrot' else 1
        prog['u_c'].value = (p.c_re, p.c_im)
        prog['u_phase'].value = phase
        prog['u_rotate'].value = p.rotate
        prog['u_sym'].value = max(1, int(p.sym))

        vao.render(moderngl.TRIANGLE_STRIP)
        data = fbo.read(components=3, alignment=1)
        # Write PPM
        frame_path = out_dir / f"{idx:06d}.ppm"
        with frame_path.open('wb') as f:
            f.write(f"P6\n{width} {height}\n255\n".encode('ascii'))
            f.write(data)

    fbo.release()
    vao.release()
    vbo.release()
    prog.release()
    ctx.release()

