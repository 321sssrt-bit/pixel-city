/**
 * Faithful WebGL2 (#version 300 es) ports of the 5 Afterbloom Paper Diorama shaders
 * adapted for the organic Guangzhou New Central Axis + Pearl River Year-End Tribute.
 */

export const MAX_LIGHTS = 24;
export const MAX_SHIMMERS = 8;

// ---------------------------------------------------------------------------
// Shared Fullscreen / World Quad Vertex Shaders
// ---------------------------------------------------------------------------

export const FULLSCREEN_VS = `#version 300 es
precision highp float;

const vec2 POS[4] = vec2[4](
  vec2(-1.0,  1.0),
  vec2( 1.0,  1.0),
  vec2(-1.0, -1.0),
  vec2( 1.0, -1.0)
);
const vec2 UVS[4] = vec2[4](
  vec2(0.0, 0.0),
  vec2(1.0, 0.0),
  vec2(0.0, 1.0),
  vec2(1.0, 1.0)
);

out vec2 v_uv;

void main() {
  vec2 p = POS[gl_VertexID];
  v_uv = UVS[gl_VertexID];
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

export const WORLD_QUAD_VS = `#version 300 es
precision highp float;

// Unit quad corners: (0,0)=TL, (1,0)=TR, (0,1)=BL, (1,1)=BR
const vec2 CORNERS[4] = vec2[4](
  vec2(0.0, 0.0),
  vec2(1.0, 0.0),
  vec2(0.0, 1.0),
  vec2(1.0, 1.0)
);

// Affine 2D transform from local sprite space (lx, ly) relative to anchor into world space:
//   world = u_origin + lx * u_axis_x + ly * u_axis_y
// For a standard sprite with anchor (ax, ay) and size (w, h):
//   lx = corner.x * w - ax,  ly = corner.y * h - ay
uniform vec2 u_size;
uniform vec2 u_anchor;
uniform vec2 u_origin;
uniform vec2 u_axis_x;
uniform vec2 u_axis_y;
uniform vec4 u_uv_rect; // (u0, v0, du, dv)

// Camera / FBO projection:
//   ndc.x = (world.x - u_cam_pos.x) * u_cam_scale.x + u_cam_offset.x
//   ndc.y = (world.y - u_cam_pos.y) * u_cam_scale.y + u_cam_offset.y
uniform vec2 u_cam_pos;
uniform vec2 u_cam_scale;
uniform vec2 u_cam_offset;

out vec2 v_uv;
out vec2 v_world_pos;

void main() {
  vec2 c = CORNERS[gl_VertexID];
  vec2 local_px = c * u_size - u_anchor;
  vec2 wp = u_origin + local_px.x * u_axis_x + local_px.y * u_axis_y;
  v_world_pos = wp;
  v_uv = u_uv_rect.xy + c * u_uv_rect.zw;
  vec2 ndc = (wp - u_cam_pos) * u_cam_scale + u_cam_offset;
  gl_Position = vec4(ndc, 0.0, 1.0);
}
`;

// ---------------------------------------------------------------------------
// PASS 1: Archival Paper Backdrop + Cartographic Hairlines (iso_paper_backdrop)
// ---------------------------------------------------------------------------

export const PAPER_BACKDROP_FS = `#version 300 es
precision highp float;

uniform float u_dawn_amount;
uniform float u_dusk_amount;
uniform float u_blue_hour_amount;
uniform float u_night_amount;
uniform float u_moon_phase;
uniform float u_time_sec;
uniform vec2 u_viewport_size;
uniform float u_pixel_scale;

// Camera inverse to paint whisper-light world-space cartographic paper lines
uniform vec2 u_cam_pos;
uniform float u_cam_zoom;
uniform vec2 u_axis_center;

in vec2 v_uv;
out vec4 fragColor;

float hash12(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.xx + p3.yz) * p3.zy);
}

float star_mask(vec2 px, vec2 v_size, float t) {
  vec2 uv_px = (px + 0.5) / v_size;
  if (uv_px.y < 0.035 || uv_px.y > 0.88) return 0.0;
  if (uv_px.x < 0.03 || uv_px.x > 0.97) return 0.0;
  if (uv_px.y < 0.14 && uv_px.x < 0.25) return 0.0;

  float cell_size = 20.0;
  vec2 cell = floor(px / cell_size);
  vec2 rnd = hash22(cell + vec2(17.0, 43.0));
  if (rnd.x < 0.48) return 0.0;

  vec2 star_pos = cell * cell_size + floor(vec2(3.0) + rnd * (cell_size - 6.0));
  vec2 d = abs(px - star_pos);
  float manhattan = d.x + d.y;

  float phase = hash12(cell + vec2(91.0, 13.0)) * 6.2831853;
  float speed = 0.85 + hash12(cell + vec2(5.0, 77.0)) * 1.15;
  float twinkle = 0.68 + 0.32 * sin(t * speed + phase);

  float is_plus = step(0.76, rnd.y);
  float dot_hit = step(manhattan, 0.1);
  float arm_hit = step(manhattan, 1.1) * (1.0 - dot_hit);

  float horizon_fade = 1.0 - smoothstep(0.62, 0.88, uv_px.y);
  float shape = max(dot_hit, is_plus * arm_hit * 0.62);
  return shape * twinkle * horizon_fade;
}

vec2 crescent_moon_mask(vec2 px, vec2 v_size, float moon_phase) {
  // Positioned cleanly in unobstructed upper-left indigo sky pocket (x: 0.27 -> 0.43, y: 0.12-0.18)
  float mp = clamp(moon_phase, 0.0, 1.0);
  vec2 center = floor(v_size * vec2(mix(0.27, 0.43, mp), mix(0.18, 0.12, sin(mp * 3.14159))));
  vec2 rel = px - center;
  float outer_r = 14.8;
  float inner_r = 12.6;
  vec2 cutout_offset = vec2(-5.4, -2.7);
  float d_outer = length(rel);
  float d_inner = length(rel - cutout_offset);
  float body = step(d_outer, outer_r) * step(inner_r, d_inner);
  float edge_shade = step(outer_r - 1.5, d_outer) * body;
  float halo = (1.0 - smoothstep(outer_r - 1.0, outer_r + 14.0, d_outer)) * (1.0 - body);
  return vec2(body * (1.0 - 0.12 * edge_shade), halo);
}

void main() {
  vec2 safe_vp = max(u_viewport_size, vec2(1.0));
  vec2 uv = v_uv;

  float eff_dawn = clamp(u_dawn_amount, 0.0, 1.0);
  float eff_dusk = clamp(u_dusk_amount, 0.0, 1.0);
  float eff_blue = clamp(u_blue_hour_amount, 0.0, 1.0);
  float eff_night = clamp(u_night_amount, 0.0, 1.0);

  // Palette-locked archival paper gradients (Day / Dawn / Dusk / Blue Hour #455A83 / Night)
  vec3 day_center   = vec3(0.9843, 0.9686, 0.9176); // #FBF7EA
  vec3 day_edge     = vec3(0.9569, 0.9294, 0.8510); // #F4EDD9
  vec3 dawn_center  = vec3(0.9333, 0.8784, 0.9137); // #EEE0E9 cool lavender-rose dawn paper
  vec3 dawn_edge    = vec3(0.8667, 0.8000, 0.8627); // #DDCCDC
  vec3 dusk_center  = vec3(0.9490, 0.8706, 0.7529); // #F2DEC0
  vec3 dusk_edge    = vec3(0.9020, 0.8078, 0.6667); // #E6CEAA
  vec3 blue_zenith  = vec3(0.2706, 0.3529, 0.5137); // #455A83 rich twilight Blue Hour indigo
  vec3 blue_horizon = vec3(0.4588, 0.4431, 0.5686); // warm violet-amber twilight horizon glow
  vec3 night_center = vec3(0.1176, 0.1451, 0.2196); // #1E2538
  vec3 night_edge   = vec3(0.0902, 0.1137, 0.1804); // #171D2E

  vec2 aspect_uv = (uv - vec2(0.5)) * vec2(safe_vp.x / max(safe_vp.y, 1.0), 1.0);
  float radial = clamp(length(aspect_uv) * 1.15, 0.0, 1.0);
  float vig = smoothstep(0.18, 1.0, radial);

  vec3 col = mix(day_center, day_edge, vig);
  if (eff_dawn > 0.001) {
    col = mix(col, mix(dawn_center, dawn_edge, vig), eff_dawn);
  }
  if (eff_dusk > 0.001) {
    col = mix(col, mix(dusk_center, dusk_edge, vig), eff_dusk);
  }
  if (eff_night > 0.001) {
    col = mix(col, mix(night_center, night_edge, vig), eff_night);
  }
  if (eff_blue > 0.001) {
    vec3 blue_sky = mix(blue_zenith, blue_horizon, smoothstep(0.35, 1.0, uv.y));
    blue_sky += vec3(0.14, 0.08, 0.03) * smoothstep(0.58, 1.0, uv.y) * (1.0 - eff_night * 0.5);
    col = mix(col, blue_sky, eff_blue * 0.85);
  }

  // Woven archival rice-paper fiber + fine tooth grain
  vec2 frag_px = uv * safe_vp;
  float h_fiber = sin(frag_px.y * 0.75 + sin(frag_px.x * 0.06) * 1.4) * 0.5 + 0.5;
  float v_fiber = sin(frag_px.x * 0.55 + cos(frag_px.y * 0.05) * 1.2) * 0.5 + 0.5;
  float tooth = hash12(floor(frag_px * 0.5)) - 0.5;
  float grain = ((h_fiber * 0.55 + v_fiber * 0.45) - 0.5) * 0.011 + tooth * 0.012;
  float grain_scale = mix(1.0, 0.55, eff_night);
  col += vec3(grain * grain_scale, grain * grain_scale * 0.94, grain * grain_scale * 0.82);

  // Whisper-light world-space cartographic paper hairlines (2:1 isometric survey grid + Pearl River continuation)
  vec2 world_p = u_cam_pos + (frag_px - safe_vp * 0.5) / max(u_cam_zoom, 0.05);
  vec2 rel = world_p - u_axis_center;
  float iso_u = (rel.x / 16.0 + rel.y / 8.0) * 0.5;
  float iso_v = (rel.y / 8.0 - rel.x / 16.0) * 0.5;
  float line_w = 0.06 / max(u_cam_zoom, 0.5);
  float grid_u = abs(fract(iso_u / 8.0 + 0.5) - 0.5);
  float grid_v = abs(fract(iso_v / 8.0 + 0.5) - 0.5);
  float grid_hit = max(1.0 - smoothstep(0.0, line_w, grid_u), 1.0 - smoothstep(0.0, line_w, grid_v));

  // Faint concentric survey rings centered on Guangzhou axis
  float r_world = length(rel * vec2(1.0, 1.35));
  float ring = 1.0 - smoothstep(0.0, 1.15 / max(u_cam_zoom, 0.5), abs(mod(r_world, 280.0) - 140.0));
  float ring_dash = step(0.45, fract(atan(rel.y, rel.x) * 18.0));

  vec3 ink_line = mix(vec3(0.44, 0.36, 0.28), vec3(0.55, 0.40, 0.32), eff_dusk);
  ink_line = mix(ink_line, vec3(0.36, 0.46, 0.66), eff_night);
  float hairline_a = grid_hit * 0.040 + ring * ring_dash * 0.032;
  col = mix(col, ink_line, clamp(hairline_a, 0.0, 0.12));

  // Starry Indigo Blueprint Night: crisp pixel-snapped cream stars + delicate crescent moon
  float night_sky = smoothstep(0.15, 0.85, eff_night);
  if (night_sky > 0.001) {
    float p_scale = max(1.0, floor(u_pixel_scale + 0.5));
    vec2 v_size = floor(safe_vp / p_scale);
    vec2 px = floor(frag_px / p_scale);

    vec3 cream_star = vec3(0.9843, 0.9569, 0.8627); // #FBF4DC
    vec3 moon_warm  = vec3(0.9922, 0.9647, 0.8706);

    vec2 moon = crescent_moon_mask(px, v_size, u_moon_phase);
    float star = star_mask(px, v_size, u_time_sec);
    star *= (1.0 - step(0.25, moon.y));

    col += moon_warm * (moon.y * 0.065 * night_sky);
    col = mix(col, cream_star, clamp(star * night_sky, 0.0, 1.0));
    col = mix(col, moon_warm, clamp(moon.x * night_sky, 0.0, 1.0));
  }

  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

// ---------------------------------------------------------------------------
// Organic Cutaway Slab Drop-Shadow (derived directly from island_clip!)
// ---------------------------------------------------------------------------

export const SLAB_SHADOW_FS = `#version 300 es
precision highp float;

uniform sampler2D u_island_clip;
uniform vec2 u_canvas_size;
uniform float u_cliff_h;
uniform float u_dusk_amount;
uniform float u_night_amount;

in vec2 v_uv;
out vec4 fragColor;

float sample_clip(vec2 uv) {
  if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0) return 0.0;
  return step(0.5, texture(u_island_clip, uv).a);
}

void main() {
  vec2 inv = 1.0 / max(u_canvas_size, vec2(1.0));
  // Inner crisp plinth shadow hugged beneath organic silhouette
  vec2 off_in = vec2(-2.0, -(u_cliff_h + 1.0)) * inv;
  float s_in = sample_clip(v_uv + off_in);

  // Outer feathered table drop shadow (5-tap organic silhouette blur)
  vec2 off_out = vec2(-4.5, -(u_cliff_h + 5.5)) * inv;
  float s_out = 0.0;
  s_out += sample_clip(v_uv + off_out) * 0.36;
  s_out += sample_clip(v_uv + off_out + vec2( 3.0,  0.0) * inv) * 0.16;
  s_out += sample_clip(v_uv + off_out + vec2(-3.0,  0.0) * inv) * 0.16;
  s_out += sample_clip(v_uv + off_out + vec2( 0.0,  2.5) * inv) * 0.16;
  s_out += sample_clip(v_uv + off_out + vec2( 0.0, -2.5) * inv) * 0.16;

  float a_in = mix(0.115, 0.14, u_dusk_amount);
  a_in = mix(a_in, 0.28, u_night_amount);
  float a_out = mix(0.072, 0.095, u_dusk_amount);
  a_out = mix(a_out, 0.18, u_night_amount);

  float alpha = clamp(s_in * a_in + s_out * a_out, 0.0, 0.42);
  if (alpha < 0.002) discard;

  vec3 day_col = vec3(0.26, 0.19, 0.13);
  vec3 dusk_col = vec3(0.22, 0.14, 0.16);
  vec3 night_col = vec3(0.04, 0.06, 0.12);
  vec3 col = mix(day_col, dusk_col, u_dusk_amount);
  col = mix(col, night_col, u_night_amount);

  fragColor = vec4(col, alpha);
}
`;

// ---------------------------------------------------------------------------
// PASS 2: Surface & Landmark Editorial Grading (iso_diorama_grade)
// ---------------------------------------------------------------------------

export const DIORAMA_GRADE_FS = `#version 300 es
precision highp float;

uniform sampler2D u_tex;
uniform sampler2D u_normal_tex;
uniform sampler2D u_emit_tex;
uniform vec2 u_tex_pixel_size;

uniform float u_has_normal;
uniform float u_has_emit;
uniform float u_architectural_finish;
uniform float u_foliage_finish;
uniform float u_ground_finish;

uniform float u_dawn_amount;
uniform float u_dusk_amount;
uniform float u_blue_hour_amount;
uniform float u_night_amount;
uniform float u_emit_wave;
uniform float u_late_dim;
uniform float u_hover_highlight;
uniform float u_time_sec;
uniform float u_special_fx; // 0 = standard, 1 = Canton Tower LED bands, 2 = Haixinsha LED sails

uniform vec3 u_sun_dir;
uniform vec4 u_point_lights[${MAX_LIGHTS}];
uniform vec3 u_point_light_colors[${MAX_LIGHTS}];
uniform int u_point_light_count;

in vec2 v_uv;
in vec2 v_world_pos;
out vec4 fragColor;

void main() {
  vec4 base = texture(u_tex, v_uv);
  if (base.a < 0.01) discard;

  vec3 raw_albedo = base.rgb;
  float raw_luma = dot(raw_albedo, vec3(0.299, 0.587, 0.114));
  float outline_protect = smoothstep(0.15, 0.32, raw_luma);

  // Reedlight editorial chroma calibration (~17% quieter than raw cartoon hues)
  vec3 albedo = mix(vec3(raw_luma), raw_albedo, 0.83);
  albedo *= mix(vec3(0.98, 0.98, 0.99), vec3(1.015, 1.00, 0.965), smoothstep(0.42, 0.88, raw_luma));
  float luma = dot(albedo, vec3(0.299, 0.587, 0.114));

  // Decode tangent normal (+X right, +Y UP, +Z toward viewer)
  vec3 N = vec3(0.0, 0.35, 0.93);
  if (u_has_normal > 0.5) {
    vec4 n_tex = texture(u_normal_tex, v_uv);
    if (n_tex.a > 0.05) {
      vec3 decoded = n_tex.rgb * 2.0 - 1.0;
      float len_n = length(decoded);
      if (len_n > 0.01) N = decoded / len_n;
    }
  }

  float dawn_w = clamp(u_dawn_amount, 0.0, 1.0);
  float dusk_w = clamp(u_dusk_amount, 0.0, 1.0);
  float night_w = clamp(u_night_amount, 0.0, 1.0);
  bool arch_fin = u_architectural_finish > 0.5;
  bool fol_fin = u_foliage_finish > 0.5;
  bool gnd_fin = u_ground_finish > 0.5;

  vec3 L_sun = normalize(u_sun_dir);
  float sun_dot = dot(N, L_sun);
  float ndotl_raw = clamp(sun_dot, 0.0, 1.0);
  float ndotl = clamp(sun_dot * 0.5 + 0.5, 0.0, 1.0);

  // 1. Editorial Day
  float day_relief = mix(0.83, 1.07, ndotl);
  vec3 day_tint = mix(vec3(0.89, 0.93, 0.99), vec3(1.025, 1.00, 0.955), smoothstep(0.30, 0.90, ndotl));
  vec3 day_rgb = albedo * mix(vec3(1.0), day_tint * day_relief, 0.28 + 0.72 * outline_protect);
  vec3 day_soft_ink = mix(raw_albedo, vec3(0.22, 0.18, 0.17), 0.22);
  day_rgb = mix(day_soft_ink, day_rgb, outline_protect);
  vec3 rgb = day_rgb;

  // 1b. Lavender-Rose Dawn (04:45 - 07:30)
  if (dawn_w > 0.001) {
    vec3 dawn_sun_col = vec3(1.12, 0.90, 0.88);
    vec3 dawn_amb_col = vec3(0.56, 0.54, 0.74);
    float dawn_lit = smoothstep(0.25, 0.85, ndotl);
    vec3 dawn_rgb = albedo * mix(dawn_amb_col, dawn_sun_col, dawn_lit);
    vec3 dawn_ink = mix(raw_albedo * vec3(0.58, 0.52, 0.66), vec3(0.18, 0.16, 0.24), 0.28);
    dawn_rgb = mix(dawn_ink, dawn_rgb, outline_protect);
    rgb = mix(rgb, dawn_rgb, dawn_w);
  }

  // 2. Architectural Dusk (cool plum-indigo shadow vs terracotta-gold sun)
  if (dusk_w > 0.001) {
    vec3 dusk_sun_col = vec3(1.22, 0.86, 0.56);
    vec3 dusk_amb_col = vec3(0.36, 0.34, 0.50);
    float dusk_lit = smoothstep(0.24, 0.84, ndotl);
    vec3 dusk_grade = mix(dusk_amb_col, dusk_sun_col, dusk_lit);
    vec3 dusk_rgb = albedo * dusk_grade + vec3(0.032, 0.014, 0.003) * ndotl_raw * outline_protect;
    vec3 dusk_ink = mix(raw_albedo * vec3(0.62, 0.55, 0.68), vec3(0.16, 0.14, 0.22), 0.30);
    dusk_rgb = mix(dusk_ink, dusk_rgb, outline_protect);
    rgb = mix(rgb, dusk_rgb, dusk_w);
  }

  // 2b. Blue Hour (18:10 - 19:45): rich cobalt-indigo twilight ambient with warm horizon bounce
  float blue_w = clamp(u_blue_hour_amount, 0.0, 1.0);
  if (blue_w > 0.001) {
    vec3 blue_amb = vec3(0.36, 0.46, 0.72);
    vec3 blue_rim = vec3(0.74, 0.56, 0.62) * smoothstep(0.30, 0.90, ndotl);
    vec3 blue_rgb = albedo * (blue_amb + blue_rim * 0.45);
    vec3 blue_ink = mix(raw_albedo * vec3(0.34, 0.40, 0.58), vec3(0.12, 0.16, 0.28), 0.36);
    blue_rgb = mix(blue_ink, blue_rgb, outline_protect);
    rgb = mix(rgb, blue_rgb, blue_w * 0.72);
  }

  // 3. Starry Night Chiaroscuro
  if (night_w > 0.001) {
    vec3 cool_albedo = mix(albedo, vec3(luma), 0.18);
    vec3 night_amb = vec3(0.21, 0.27, 0.44);
    const vec3 L_moon = vec3(0.421192, 0.722044, 0.551561);
    float moon_ndotl = clamp(dot(N, L_moon), 0.0, 1.0);
    vec3 moon_rim = vec3(0.15, 0.21, 0.33) * moon_ndotl * outline_protect;
    vec3 night_rgb = cool_albedo * (night_amb + moon_rim);
    vec3 night_ink = mix(raw_albedo * vec3(0.26, 0.31, 0.45), vec3(0.098, 0.125, 0.188), 0.42);
    night_rgb = mix(night_ink, night_rgb, outline_protect);
    rgb = mix(rgb, night_rgb, night_w);
  }

  // Material finishes (faithful upstream branches)
  if (gnd_fin) {
    float green = smoothstep(0.075, 0.24, raw_albedo.g - raw_albedo.b)
      * (1.0 - smoothstep(0.0, 0.08, raw_albedo.r - raw_albedo.g));
    float seed = smoothstep(0.46, 0.97, raw_luma);
    vec3 grass = mix(vec3(0.36, 0.55, 0.34), vec3(0.83, 0.87, 0.48), seed);
    vec3 evening = mix(vec3(0.41, 0.40, 0.39), vec3(0.96, 0.72, 0.43), seed);
    vec3 moon = mix(vec3(0.10, 0.17, 0.26), vec3(0.31, 0.43, 0.48), seed);
    vec3 field = mix(mix(grass, evening, dusk_w), moon, night_w);
    rgb = mix(rgb, field * (0.965 + ndotl * 0.04), green * 0.65 * outline_protect);
  }

  if (arch_fin || fol_fin) {
    float light = smoothstep(-0.12, 0.86, sun_dot);
    float leaf = fol_fin ? 1.0 : 0.0;
    vec3 sky_fill = mix(vec3(0.78, 0.90, 1.08), vec3(0.70, 0.96, 1.08), leaf);
    vec3 sun = mix(vec3(1.055, 1.02, 0.94), vec3(1.02, 1.08, 0.91), leaf);
    vec3 lit = rgb * mix(sky_fill, sun, light);
    vec3 bounce = albedo * vec3(0.58, 0.62, 0.85) + vec3(0.052, 0.046, 0.10);
    lit = mix(lit, bounce, dusk_w * (1.0 - light * 0.98) * 0.68);
    rgb = mix(rgb, lit, (1.0 - night_w) * outline_protect);

    // East-face morning illumination balance: compensates pre-baked SW brightness so East-lit Sunrise
    // -> Overhead Noon -> West-lit Sunset reads unmistakably and richly!
    if (L_sun.x > 0.05 && u_has_normal > 0.5) {
      float east_factor = clamp((L_sun.x - 0.05) / 0.85, 0.0, 1.0) * (1.0 - night_w) * outline_protect;
      float east_face = smoothstep(0.10, 0.45, N.x);
      float west_face = smoothstep(-0.10, -0.45, N.x);
      vec3 east_lift = mix(vec3(1.0), vec3(1.22, 1.15, 1.02), east_face * east_factor);
      vec3 west_shade = mix(vec3(1.0), vec3(0.79, 0.84, 0.94), west_face * east_factor);
      rgb *= east_lift * west_shade;
    }
  }

  if (arch_fin && outline_protect > 0.25) {
    ivec3 key = ivec3(round(raw_albedo * 255.0));
    int swatch = key.r * 65536 + key.g * 256 + key.b;
    bool steel = swatch == 0x56616E || swatch == 0x82909E || swatch == 0xB8C4CF || swatch == 0x464A57 || swatch == 0xB8C0C8 || swatch == 0xDCE4E8;
    bool copper = swatch == 0xC4733B || swatch == 0xE6A364 || swatch == 0x9E6348;
    bool glass = swatch == 0x627D8C || swatch == 0x7AA7BF || swatch == 0x5CB7B8 || swatch == 0x8BBBD4 || swatch == 0x6E90A8 || swatch == 0x7BC8E6;
    bool stone = swatch == 0x8A7E6B || swatch == 0x9E937B || swatch == 0xC2B79E ||
      swatch == 0xD6CCB6 || swatch == 0xEAE3D0 || swatch == 0xEFE9D8 ||
      swatch == 0xBFB092 || swatch == 0xDFD2B6 || swatch == 0xF3EAD6 || swatch == 0xD9C2AC;
    bool timber = swatch == 0x603F26 || swatch == 0x784F28 || swatch == 0x9E6E35 ||
      swatch == 0xC6934B || swatch == 0xE0B46C;
    bool tile = swatch == 0x8C3A28 || swatch == 0xA34730 || swatch == 0xA95439 ||
      swatch == 0xC85F40 || swatch == 0xDF7B57;

    // Also allow broad glass/steel detection for custom curtain-wall swatches
    if (!glass && !steel && raw_albedo.b > raw_albedo.r + 0.08 && raw_luma > 0.34 && raw_luma < 0.82) {
      glass = true;
    }

    if ((stone || timber || tile) && N.y < 0.50 && u_has_normal > 0.5) {
      vec2 above = v_uv - vec2(0.0, u_tex_pixel_size.y * 2.0);
      vec4 lip = texture(u_normal_tex, max(above, vec2(0.0)));
      float ceiling = lip.a * smoothstep(0.67, 0.90, lip.g) * step(0.0, above.y);
      float diffuse_sky = 1.0 - 0.50 * night_w;
      rgb *= vec3(1.0) - vec3(0.15, 0.13, 0.085) * ceiling * diffuse_sky;
    }

    if (timber || tile) {
      float diffuse = smoothstep(-0.34, 0.95, sun_dot);
      rgb *= mix(vec3(0.84, 0.86, 0.93), vec3(1.04, 1.01, 0.97), diffuse);
    } else if (stone) {
      float incidence = smoothstep(-0.05, 0.96, sun_dot);
      vec3 diffuse = mix(vec3(0.82, 0.87, 0.96), vec3(1.02, 1.00, 0.97), incidence);
      rgb *= mix(diffuse, vec3(0.96), night_w);
    } else if (steel || copper || glass) {
      vec3 half_dir = normalize(L_sun + vec3(0.0, 0.0, 1.0));
      float focus = pow(max(dot(N, half_dir), 0.0), steel ? 48.0 : 68.0);
      float glint = floor(focus * 4.0 + 0.32) / 4.0;
      vec3 sky_light = mix(vec3(0.77, 0.89, 1.0), vec3(1.0, 0.69, 0.37), dusk_w);
      sky_light = mix(sky_light, vec3(0.36, 0.53, 0.84), night_w);
      vec3 finish = copper ? vec3(1.0, 0.71, 0.39) : vec3(0.86, 0.97, 1.0);
      float sky = smoothstep(0.06, 0.53, N.y);
      rgb *= mix(0.82, 1.04, sky);
      rgb += finish * sky_light * (0.09 * sky + glint * 0.30);
    }
  }

  // 5. Real-Time Normal-Mapped Multi-Point Urban Illumination (expanded to 24 lights)
  int count = clamp(u_point_light_count, 0, ${MAX_LIGHTS});
  if (count > 0) {
    vec3 light_accum = vec3(0.0);
    for (int i = 0; i < ${MAX_LIGHTS}; i++) {
      if (i >= count) break;
      vec4 pl = u_point_lights[i];
      float intensity = pl.w;
      if (intensity <= 0.001) continue;
      vec2 lp = pl.xy;
      float radius = max(pl.z, 1.0);
      vec2 d = v_world_pos - lp;
      vec2 d_iso = vec2(d.x, d.y * 1.46);
      float dist_sq = dot(d_iso, d_iso);
      if (dist_sq >= radius * radius) continue;

      float dist = sqrt(dist_sq);
      float norm_d = clamp(1.0 - dist / radius, 0.0, 1.0);
      float att = norm_d * norm_d * (1.60 - 0.60 * norm_d);

      vec3 L = normalize(vec3(lp.x - v_world_pos.x, -(lp.y - v_world_pos.y) + 18.0, 26.0));
      float p_ndotl = mix(0.42, 1.0, clamp(dot(N, L) * 0.65 + 0.35, 0.0, 1.0));

      float s1 = smoothstep(0.0, 0.46, att);
      float s2 = smoothstep(0.54, 0.94, att);
      vec3 custom_c = u_point_light_colors[i];
      vec3 lcol;
      if (custom_c.r + custom_c.g + custom_c.b > 0.05) {
        lcol = mix(custom_c * 0.78, custom_c, s1);
        lcol = mix(lcol, min(vec3(1.0), custom_c * 1.18 + vec3(0.12)), s2);
      } else {
        lcol = mix(vec3(0.88, 0.43, 0.16), vec3(1.00, 0.722, 0.329), s1);
        lcol = mix(lcol, vec3(1.00, 0.91, 0.62), s2);
      }
      light_accum += lcol * (att * p_ndotl * intensity);
    }

    float max_l = max(light_accum.r, max(light_accum.g, light_accum.b));
    if (max_l > 0.001) {
      float ink_gate = mix(0.26, 1.0, outline_protect);
      vec3 light_compressed = light_accum / (vec3(1.0) + light_accum * 0.80);
      float lamp_gain = 1.24 + 0.16 * dusk_w;
      rgb += albedo * light_compressed * (lamp_gain * ink_gate);
      rgb += light_compressed * vec3(0.044, 0.025, 0.008) * (outline_protect * outline_protect);
    }
  }

  // 6. Emissive glowing windows, landmarks, North-to-South progressive dusk wave & Year-End LED magic
  if (u_has_emit > 0.5) {
    float base_gain = clamp(dusk_w * (arch_fin ? 0.68 : 0.48) + blue_w * 0.88 + night_w * 1.08 + dawn_w * 0.30, 0.0, 1.14);
    // 25% North-to-South spatial turn-on delay (Tianhe lights first -> Twin Towers -> Haixinsha -> Canton Tower!)
    float ns_t = clamp((v_world_pos.y + 380.0) / 760.0, 0.0, 1.0);
    float local_wave = clamp((u_emit_wave - ns_t * 0.25) / 0.75, 0.0, 1.0);
    vec2 win_cell = floor(v_world_pos / 6.0);
    float win_rnd = fract(sin(dot(win_cell, vec2(12.9898, 78.233))) * 43758.5453);
    float wave_gate = u_special_fx > 0.5
      ? smoothstep(0.04, 0.42, max(local_wave, night_w + blue_w * 0.7 + dusk_w * 0.5))
      : smoothstep(win_rnd * 0.78, win_rnd * 0.78 + 0.18, local_wave);
    // Late-night office dimming (00:30-04:45): keeps hero LEDs & partial skyline alive
    float late_keep = (u_special_fx > 0.5) ? 1.0 : mix(1.0, (win_rnd > 0.58 ? 0.90 : 0.18), clamp(u_late_dim, 0.0, 1.0));
    float emit_gain = base_gain * wave_gate * late_keep;
    if (emit_gain > 0.001) {
      vec4 em = texture(u_emit_tex, v_uv);

      // Vertical interior bounce onto adjacent stone/plaster reveal
      if (arch_fin && em.a < 0.01 && outline_protect > 0.30) {
        vec2 d = vec2(0.0, u_tex_pixel_size.y * 2.0);
        float aperture = texture(u_emit_tex, clamp(v_uv - d, vec2(0.0), vec2(1.0))).a;
        aperture += texture(u_emit_tex, clamp(v_uv + d, vec2(0.0), vec2(1.0))).a * 0.55;
        rgb += vec3(0.14, 0.068, 0.018) * min(1.0, aperture) * outline_protect * emit_gain;
      }

      float mullion_guard = mix(0.28, 1.0, outline_protect);
      float em_mask = em.a * step(0.02, max(em.r, max(em.g, em.b))) * mullion_guard;
      if (em_mask > 0.01) {
        vec3 em_col = em.rgb;

        // Canton Tower flowing festive New Year LED light bands at night/dusk
        if (u_special_fx > 0.5 && u_special_fx < 1.5) {
          float band_phase = v_uv.y * 14.0 - u_time_sec * 1.45;
          float wave = 0.5 + 0.5 * sin(band_phase);
          vec3 c_gold = vec3(1.00, 0.80, 0.34);
          vec3 c_rose = vec3(1.00, 0.36, 0.62);
          vec3 c_cyan = vec3(0.38, 0.90, 1.00);
          vec3 c_viol = vec3(0.66, 0.48, 1.00);
          float seg = fract(band_phase * 0.159155);
          vec3 fest = seg < 0.25
            ? mix(c_gold, c_rose, seg * 4.0)
            : (seg < 0.5
              ? mix(c_rose, c_viol, (seg - 0.25) * 4.0)
              : (seg < 0.75
                ? mix(c_viol, c_cyan, (seg - 0.5) * 4.0)
                : mix(c_cyan, c_gold, (seg - 0.75) * 4.0)));
          // Blend subtly with authored emit so artist hues stay dominant while flowing gracefully
          em_col = mix(em_col, fest, 0.42 * night_w + 0.18 * dusk_w) * (0.88 + 0.22 * wave);
        } else if (u_special_fx > 1.5 && u_special_fx < 2.5) {
          // Haixinsha 4 LED sail screens gentle Year-End wave shimmer
          float sail_wave = 0.86 + 0.18 * sin(v_uv.x * 18.0 - u_time_sec * 1.8 + v_uv.y * 6.0);
          em_col *= sail_wave;
        }

        vec3 em_lit = em_col * emit_gain;
        float em_peak = max(em_lit.r, max(em_lit.g, em_lit.b));
        vec3 em_soft = em_lit / (1.0 + max(0.0, em_peak - 0.84) * 0.65);
        float replace_w = clamp(emit_gain * 0.80, 0.0, 0.90) * em_mask;
        rgb = rgb * (1.0 - replace_w) + em_soft * em_mask;
      }
    }
  }

  // Highlight shoulder compression on architecture
  if (arch_fin) {
    float peak = max(rgb.r, max(rgb.g, rgb.b));
    float excess = max(peak - 0.86, 0.0);
    rgb *= (0.86 + excess / (1.0 + excess * 7.5)) / max(peak, 0.86);
  }

  // Gentle warm hover/selection highlight
  if (u_hover_highlight > 0.001) {
    vec3 lift = vec3(0.14, 0.11, 0.07) * outline_protect;
    rgb = mix(rgb, rgb + lift, clamp(u_hover_highlight, 0.0, 1.0));
  }

  fragColor = vec4(clamp(rgb, 0.0, 1.0), base.a);
}
`;

// ---------------------------------------------------------------------------
// Silhouette Caster Shader (for Pass 4 offscreen Shadow FBO)
// ---------------------------------------------------------------------------

export const SILHOUETTE_FS = `#version 300 es
precision highp float;

uniform sampler2D u_tex;
in vec2 v_uv;
out vec4 fragColor;

void main() {
  float a = texture(u_tex, v_uv).a;
  if (a < 0.45) discard;
  fragColor = vec4(0.0, 0.0, 0.0, 1.0);
}
`;

// ---------------------------------------------------------------------------
// PASS 3: Pearl River Reflection & Ripples (iso_water_reflection)
// ---------------------------------------------------------------------------

export const WATER_REFLECTION_FS = `#version 300 es
precision highp float;

uniform sampler2D u_river_mask;
uniform sampler2D u_reflection_tex;
uniform vec2 u_canvas_size;
uniform float u_time_sec;
uniform float u_dawn_amount;
uniform float u_dusk_amount;
uniform float u_blue_hour_amount;
uniform float u_night_amount;
uniform vec4 u_water_shimmer_anchors[${MAX_SHIMMERS}];
uniform vec3 u_water_shimmer_colors[${MAX_SHIMMERS}];
uniform int u_water_shimmer_count;

in vec2 v_uv;
in vec2 v_world_pos;
out vec4 fragColor;

float hash12(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.xx + p3.yz) * p3.zy);
}

void main() {
  vec4 m_sample = texture(u_river_mask, v_uv);
  if (m_sample.a < 0.5) discard;

  vec2 tex_size = max(u_canvas_size, vec2(16.0));
  vec2 inv_tex = 1.0 / tex_size;
  vec2 mask_px = floor(v_uv * tex_size);
  vec2 px = floor(v_world_pos);
  float dusk_w = clamp(u_dusk_amount, 0.0, 1.0);
  float night_w = clamp(u_night_amount, 0.0, 1.0);

  // Detect shallow shore margin (1..3 px) and northern bank overhang shade
  float shore_prox = 0.0;
  float bank_above = 0.0;
  for (int s = 1; s <= 3; s++) {
    float sf = float(s);
    vec2 u_up = clamp((mask_px + vec2(0.0, -sf) + 0.5) * inv_tex, vec2(0.001), vec2(0.999));
    bool hit_up = texture(u_river_mask, u_up).a < 0.5;
    if (hit_up && bank_above == 0.0) {
      bank_above = 1.0 - float(s - 1) * 0.30;
    }
    if (shore_prox == 0.0) {
      if (hit_up) {
        shore_prox = 1.0 - (sf - 1.0) * 0.32;
      } else {
        vec2 u_dn = clamp((mask_px + vec2(0.0,  sf) + 0.5) * inv_tex, vec2(0.001), vec2(0.999));
        vec2 u_lf = clamp((mask_px + vec2(-sf, 0.0) + 0.5) * inv_tex, vec2(0.001), vec2(0.999));
        vec2 u_rt = clamp((mask_px + vec2( sf, 0.0) + 0.5) * inv_tex, vec2(0.001), vec2(0.999));
        if (texture(u_river_mask, u_dn).a < 0.5 ||
            texture(u_river_mask, u_lf).a < 0.5 ||
            texture(u_river_mask, u_rt).a < 0.5) {
          shore_prox = 1.0 - (sf - 1.0) * 0.32;
        }
      }
    }
    if (shore_prox > 0.0 && bank_above > 0.0) break;
  }

  // Approximate distance from bank for shoal/channel optics
  float shoal = clamp(shore_prox * 0.85, 0.0, 1.0);

  // Multi-frequency world-space Pearl River ripples (faithful local_river_optics port)
  vec2 p = floor(v_world_pos);
  float clock = u_time_sec;
  float drift = sin(0.071 * p.x + 0.107 * p.y + clock * 0.83);
  float swell = sin(0.032 * p.x + 0.48 * p.y + 1.34 * drift - clock * 1.66);
  float crest = sin(1.59 * p.y - 0.056 * p.x + drift + clock * 2.34);
  float cross_wave = sin(0.89 * p.y + 0.113 * p.x + 0.65 * swell - clock * 1.42);
  float surface = 0.56 * swell + 0.29 * crest + 0.15 * cross_wave;
  float glancing = smoothstep(0.45, 0.98, crest * 0.61 + cross_wave * 0.32 + swell * 0.21 + 0.18 * drift);

  vec2 tilt = vec2(surface * 2.65 + 0.78 * drift, 1.65 * crest + 0.96 * cross_wave + swell * 0.55);
  tilt *= 0.55 * (1.0 - 0.55 * shoal);

  vec2 uv1 = (mask_px + round(tilt) + 0.5) * inv_tex;
  vec4 refl = vec4(0.0);
  if (all(greaterThan(uv1, vec2(0.0))) && all(lessThan(uv1, vec2(1.0)))) {
    refl = texture(u_reflection_tex, uv1);
    vec4 neighbour = texture(u_reflection_tex, clamp(uv1 + vec2(0.0, sign(crest) * 2.0) * inv_tex, vec2(0.0), vec2(1.0)));
    refl = mix(refl, neighbour, 0.18 + 0.12 * abs(cross_wave));
    if (night_w + dusk_w > 0.02) {
      vec4 upstream = texture(u_reflection_tex, clamp(uv1 - vec2(0.0, 4.0) * inv_tex, vec2(0.0), vec2(1.0)));
      float bright = smoothstep(0.32, 0.72, max(upstream.r, max(upstream.g, upstream.b))) * upstream.a;
      refl = mix(refl, upstream, bright * (night_w + 0.4 * dusk_w) * (0.52 + 0.26 * surface));
    }
  }

  // Pearl River jade-cerulean (Day) / lavender-rose (Dawn) / dusty rose-amber (Dusk) / Blue Hour / Night
  float dawn_w = clamp(u_dawn_amount, 0.0, 1.0);
  float blue_w = clamp(u_blue_hour_amount, 0.0, 1.0);
  vec3 shoal_col = mix(vec3(0.34, 0.66, 0.60), vec3(0.80, 0.54, 0.41), dusk_w);
  vec3 reach_col = mix(vec3(0.16, 0.48, 0.56), vec3(0.39, 0.32, 0.48), dusk_w);
  vec3 deep_col  = mix(vec3(0.10, 0.29, 0.44), vec3(0.18, 0.18, 0.35), dusk_w);
  vec3 body = mix(mix(reach_col, deep_col, 0.45), shoal_col, shoal);
  if (dawn_w > 0.001) {
    body = mix(body, mix(vec3(0.30, 0.36, 0.54), vec3(0.76, 0.58, 0.66), shoal), dawn_w * 0.72);
  }
  if (blue_w > 0.001) {
    body = mix(body, mix(vec3(0.14, 0.24, 0.44), vec3(0.28, 0.36, 0.56), shoal), blue_w * 0.68);
  }
  vec3 dark = mix(vec3(0.06, 0.14, 0.28), vec3(0.14, 0.31, 0.38), shoal);
  body = mix(body, dark, night_w);

  vec3 bank_tint = mix(vec3(0.16, 0.33, 0.48), vec3(0.05, 0.09, 0.18), night_w);
  bank_tint = mix(bank_tint, vec3(0.19, 0.14, 0.22), dusk_w);

  vec3 water_col = mix(body, bank_tint, bank_above * 0.62);
  float base_alpha = mix(0.82, 0.48, shore_prox * 0.85);
  base_alpha += (1.0 - base_alpha) * (night_w * 0.28);

  vec3 out_rgb = water_col;
  float out_alpha = base_alpha;

  // Glassy flipped sprite reflections
  vec3 sky = mix(vec3(0.66, 0.85, 0.88), vec3(1.0, 0.73, 0.51), dusk_w);
  sky = mix(sky, vec3(0.38, 0.56, 0.71), night_w);
  vec3 deep = mix(vec3(0.14, 0.34, 0.45), vec3(0.19, 0.18, 0.27), dusk_w);
  deep = mix(deep, vec3(0.04, 0.11, 0.20), night_w);
  out_rgb = mix(out_rgb, deep, (0.12 - surface * 0.10) * (1.0 - shoal));

  if (refl.a > 0.04) {
    // Unpremultiply fboMirror (stored premultiplied via blendFuncSeparate) so alpha is never double-multiplied!
    vec3 straight_refl = clamp(refl.rgb / max(refl.a, 0.001), vec3(0.0), vec3(1.0));
    vec3 reflected = straight_refl * vec3(0.90, 0.95, 1.00);
    float peak_c = max(straight_refl.r, max(straight_refl.g, straight_refl.b));
    float lamp = smoothstep(0.45, 0.88, peak_c);
    float is_red_trail = smoothstep(0.30, 0.65, straight_refl.r - straight_refl.g) * smoothstep(0.60, 0.95, straight_refl.r);
    float warm_lamp = smoothstep(0.18, 0.52, straight_refl.r - straight_refl.b) * smoothstep(0.52, 0.90, straight_refl.r) * (1.0 - is_red_trail);
    reflected = mix(reflected, vec3(1.0, 0.78, 0.44), warm_lamp * 0.45);
    reflected = mix(reflected, straight_refl * 1.12, is_red_trail * 0.85);
    float keep = 0.80 - 0.30 * glancing + 0.08 * surface;
    vec3 water_body = mix(deep, reflected, 0.88);
    out_rgb = mix(out_rgb, water_body, clamp(refl.a * (keep + 0.28 * lamp * (dusk_w + blue_w + night_w)), 0.0, 0.96));
    out_alpha = mix(base_alpha, 0.93, refl.a * 0.92);
  }

  // Wave-crest sky scatter & gentle shoreline foam
  float break_up = sin(px.x * 0.14 + px.y * 0.19 - clock * 0.84) + 0.65 * surface;
  float froth = shore_prox * smoothstep(0.25, 1.05, break_up) * 0.28;
  float facet = smoothstep(0.16, 0.98, glancing) * 0.24;
  float scatter = (facet + froth) * (1.0 - 0.55 * bank_above);
  out_rgb = mix(out_rgb, sky, clamp(scatter, 0.0, 0.82));
  out_alpha = mix(out_alpha, 0.92, min(scatter, 1.0));

  // Tapered vertical festive shimmer pillars at Dusk & Night (Canton Tower, Haixinsha, Bridges, Twin Towers)
  float shimmer_vis = clamp(dusk_w * 0.36 + night_w * 1.0, 0.0, 1.0);
  if (shimmer_vis > 0.02 && u_water_shimmer_count > 0) {
    int scount = clamp(u_water_shimmer_count, 0, ${MAX_SHIMMERS});
    vec3 shimmer_accum = vec3(0.0);
    for (int i = 0; i < ${MAX_SHIMMERS}; i++) {
      if (i >= scount) break;
      vec4 an = u_water_shimmer_anchors[i];
      if (an.w <= 0.01) continue;
      float sigma = max(an.z, 6.0);
      float row_sway = round(sin(px.y * 0.62 + clock * 3.0 + float(i) * 2.1) * 1.7);
      float dx = (v_world_pos.x - an.x) + row_sway;
      float dy = v_world_pos.y - an.y;
      float taper = mix(1.0, 0.58, clamp(abs(dy) / 52.0, 0.0, 1.0));
      float eff_sig = sigma * taper;
      float x_fall = exp(-(dx * dx) / (2.0 * eff_sig * eff_sig));
      float y_fall = smoothstep(-28.0, 4.0, dy) * (1.0 - smoothstep(16.0, 56.0, dy));
      float strength = x_fall * y_fall * an.w * shimmer_vis;
      if (strength > 0.02) {
        float row_osc = sin(px.y * 2.15 + clock * 3.6 + float(i) * 1.7) * 0.5 + 0.5;
        float dash_seg = floor((px.x + round(sin(px.y * 0.8 + clock * 2.4) * 2.0)) / 3.0);
        float seg_rnd = hash12(vec2(dash_seg, px.y + float(i) * 19.0));
        float is_dash = step(0.42, row_osc * 0.65 + seg_rnd * 0.42) * step(0.20, x_fall);
        float is_core = step(0.64, row_osc * 0.72 + x_fall * 0.36) * smoothstep(0.42, 0.92, x_fall);
        vec3 base_c = u_water_shimmer_colors[i];
        if (base_c.r + base_c.g + base_c.b < 0.05) {
          base_c = vec3(0.96, 0.64, 0.26);
        }
        vec3 g_col = mix(base_c, min(vec3(1.0), base_c * 1.25 + vec3(0.18)), is_core);
        shimmer_accum += g_col * (strength * is_dash * (0.62 + 0.48 * is_core));
      }
    }
    shimmer_accum = shimmer_accum / (vec3(1.0) + shimmer_accum * 0.95);
    float s_mag = clamp(max(shimmer_accum.r, max(shimmer_accum.g, shimmer_accum.b)), 0.0, 1.0);
    if (s_mag > 0.01) {
      out_rgb = clamp(out_rgb + shimmer_accum * 0.92, 0.0, 1.0);
      out_alpha = clamp(out_alpha + s_mag * 0.22, 0.0, 0.95);
    }
  }

  // Delicate moving 1 px sunlit water glints
  float flow_x = px.x - floor(clock * 4.2);
  float flow_y = px.y + floor(clock * 2.0);
  vec2 glint_cell = floor(vec2(flow_x / 20.0, flow_y / 10.0));
  vec2 g_rnd = hash22(glint_cell + vec2(31.0, 19.0));
  if (g_rnd.x > 0.72) {
    vec2 local_g = vec2(mod(flow_x, 20.0), mod(flow_y, 10.0));
    vec2 g_pos = floor(vec2(3.0 + g_rnd.x * 10.0, 2.0 + g_rnd.y * 5.0));
    float g_len = 2.0 + floor(g_rnd.y * 3.0);
    if (abs(local_g.y - g_pos.y) < 0.5 && local_g.x >= g_pos.x && local_g.x < g_pos.x + g_len) {
      float twinkle = 0.55 + 0.45 * sin(clock * 3.0 + g_rnd.x * 12.0);
      vec3 glint_col = mix(vec3(0.84, 0.93, 0.96), vec3(0.96, 0.80, 0.68), dusk_w);
      glint_col = mix(glint_col, vec3(0.46, 0.62, 0.84), night_w);
      float glint_a = mix(0.36, 0.22, night_w) * twinkle;
      out_rgb = mix(out_rgb, glint_col, glint_a);
      out_alpha = clamp(out_alpha + glint_a * 0.14, 0.0, 0.95);
    }
  }

  fragColor = vec4(clamp(out_rgb, 0.0, 1.0), clamp(out_alpha, 0.0, 1.0));
}
`;

// ---------------------------------------------------------------------------
// PASS 4: Clipped Cast Shadows (iso_shadow_composite)
// ---------------------------------------------------------------------------

export const SHADOW_COMPOSITE_FS = `#version 300 es
precision highp float;

uniform sampler2D u_shadow_tex;
uniform sampler2D u_island_clip_tex;
uniform float u_dusk_amount;
uniform float u_night_amount;
uniform float u_shadow_strength;

in vec2 v_uv;
out vec4 fragColor;

void main() {
  float island_mask = texture(u_island_clip_tex, v_uv).a;
  if (island_mask < 0.5) discard;

  vec4 sh = texture(u_shadow_tex, v_uv);
  float density = clamp(sh.a, 0.0, 1.0);
  if (density < 0.01) discard;

  float dusk_w = clamp(u_dusk_amount, 0.0, 1.0);
  float night_w = clamp(u_night_amount, 0.0, 1.0);
  float strength = clamp(u_shadow_strength, 0.0, 1.0);
  if (strength < 0.005) discard;

  // Smooth blend between crisp quantized Day/Dusk silhouettes and soft radial Night shadows (no jump at 0.5!)
  float quant_d = (density >= 0.45) ? 1.0 : ((density >= 0.18) ? floor(density * 3.0 + 0.5) / 3.0 : 0.0);
  float night_blend = smoothstep(0.32, 0.75, night_w);
  density = mix(quant_d, density, night_blend);
  if (density < 0.01) discard;

  vec3 col_day   = vec3(0.070, 0.146, 0.297);
  vec3 col_dusk  = vec3(0.105, 0.099, 0.315);
  vec3 col_night = vec3(0.0392, 0.0549, 0.1176);

  vec3 shadow_col = mix(col_day, col_dusk, dusk_w);
  shadow_col = mix(shadow_col, col_night, night_w);

  float target_opacity = mix(0.41, 0.49, dusk_w);
  target_opacity = mix(target_opacity, 0.56, night_w) * strength;

  fragColor = vec4(shadow_col, clamp(density * target_opacity, 0.0, 0.72));
}
`;

// ---------------------------------------------------------------------------
// PASS 5: Atmosphere Overlay + Year-End Magic (iso_atmosphere_overlay, island_clip-masked!)
// ---------------------------------------------------------------------------

export const ATMOSPHERE_OVERLAY_FS = `#version 300 es
precision highp float;

uniform sampler2D u_island_clip_tex;
uniform vec2 u_canvas_size;
uniform vec2 u_canvas_center;
uniform float u_time_sec;
uniform float u_dusk_amount;
uniform float u_night_amount;
uniform vec3 u_sun_dir;
uniform vec4 u_point_lights[${MAX_LIGHTS}];
uniform vec3 u_point_light_colors[${MAX_LIGHTS}];
uniform int u_point_light_count;

in vec2 v_uv;
in vec2 v_world_pos;
out vec4 fragColor;

float hash12(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}

float sample_clip_soft(vec2 uv, float radius_px) {
  vec2 inv = radius_px / max(u_canvas_size, vec2(1.0));
  float c = 0.0;
  c += texture(u_island_clip_tex, clamp(uv, vec2(0.0), vec2(1.0))).a * 0.32;
  c += texture(u_island_clip_tex, clamp(uv + vec2( inv.x, 0.0), vec2(0.0), vec2(1.0))).a * 0.17;
  c += texture(u_island_clip_tex, clamp(uv + vec2(-inv.x, 0.0), vec2(0.0), vec2(1.0))).a * 0.17;
  c += texture(u_island_clip_tex, clamp(uv + vec2(0.0,  inv.y), vec2(0.0), vec2(1.0))).a * 0.17;
  c += texture(u_island_clip_tex, clamp(uv + vec2(0.0, -inv.y), vec2(0.0), vec2(1.0))).a * 0.17;
  return smoothstep(0.15, 0.88, c);
}

void main() {
  float dusk_w = clamp(u_dusk_amount, 0.0, 1.0);
  float night_w = clamp(u_night_amount, 0.0, 1.0);

  // Strictly clip diagonal sunbeams to the ORGANIC island_clip silhouette (never a square diamond!)
  float strict_island = sample_clip_soft(v_uv, 3.0);
  // Soft wider envelope around the organic island for night landmark blooms & drifting lanterns
  float bloom_env = max(strict_island, sample_clip_soft(v_uv, 18.0) * 0.85);

  if (strict_island <= 0.005 && bloom_env <= 0.005) discard;

  vec3 accum_rgb = vec3(0.0);
  float accum_alpha = 0.0;

  // 1. Silky Diagonal Volumetric Sunbeams tracking East -> Zenith -> West solar arc inside the organic island
  float sun_vis = 1.0 - night_w;
  if (sun_vis > 0.01 && strict_island > 0.005) {
    vec2 rel = v_world_pos - u_canvas_center;
    float slab_scale = max(u_canvas_size.x / 512.0, 1.0);
    // Sunbeams track horizontal solar direction (East morning -> vertical noon -> West sunset)
    vec2 ray_dir = normalize(vec2(-u_sun_dir.x * 0.85, 0.67));
    vec2 perp_dir = vec2(-ray_dir.y, ray_dir.x);
    float perp = dot(rel, perp_dir);
    float along = dot(rel, ray_dir);
    float inv_slab = 1.0 / slab_scale;
    float perp_scaled = perp * inv_slab;
    float along_scaled = along * inv_slab;

    float breathe = sin(u_time_sec * 0.55) * 4.0;
    float t1 = (perp_scaled + 118.0 + breathe * 0.6) * (1.0 / 24.0);
    float t2 = (perp_scaled + 22.0  - breathe * 0.5) * (1.0 / 28.0);
    float t3 = (perp_scaled - 68.0  + breathe * 0.7) * (1.0 / 24.0);
    float t4 = (perp_scaled - 148.0 - breathe * 0.4) * (1.0 / 22.0);
    float b1 = exp(-(t1 * t1)) * 0.86;
    float b2 = exp(-(t2 * t2)) * 1.00;
    float b3 = exp(-(t3 * t3)) * 0.92;
    float b4 = exp(-(t4 * t4)) * 0.74;

    float fine_shafts = 0.86 + 0.14 * sin(perp * (0.20 / sqrt(slab_scale)) + u_time_sec * 0.35);
    float length_grad = smoothstep(260.0, -165.0, along_scaled);
    float beam_raw = clamp((b1 + b2 + b3 + b4) * fine_shafts, 0.0, 1.0);
    float beam_mask = beam_raw * length_grad * strict_island;

    vec3 col_day  = vec3(1.0, 0.9686, 0.8667); // #FFF7DD
    vec3 col_dusk = vec3(1.0, 0.8157, 0.5333); // #FFD088
    vec3 beam_col = mix(col_day, col_dusk, dusk_w);
    float beam_strength = mix(0.18, 0.26, dusk_w) * sun_vis;

    float ba = beam_mask * beam_strength;
    accum_rgb += beam_col * ba;
    accum_alpha += ba;

    float trough_mask = (1.0 - smoothstep(0.14, 0.64, beam_raw)) * strict_island * sun_vis;
    float shade_a = trough_mask * mix(0.042, 0.062, dusk_w);
    vec3 shade_col = mix(vec3(0.14, 0.20, 0.30), vec3(0.20, 0.14, 0.28), dusk_w);
    accum_rgb += shade_col * shade_a;
    accum_alpha += shade_a;
  }

  // 2. Restrained Jewel-Like Radial Landmark & Lantern Bloom Halos (Dusk & Night)
  float bloom_vis = clamp(dusk_w * 0.36 + night_w * 0.96, 0.0, 1.0);
  if (bloom_vis > 0.01 && bloom_env > 0.005) {
    int count = clamp(u_point_light_count, 0, ${MAX_LIGHTS});
    vec3 bloom_rgb_raw = vec3(0.0);
    float bloom_a_raw = 0.0;
    for (int i = 0; i < ${MAX_LIGHTS}; i++) {
      if (i >= count) break;
      vec4 pl = u_point_lights[i];
      if (pl.w <= 0.01) continue;
      vec2 bulb_pos = pl.xy + vec2(0.0, -7.0);
      vec2 d = v_world_pos - bulb_pos;
      vec2 d_iso = vec2(d.x, d.y * 1.12);
      float dist_sq = dot(d_iso, d_iso);
      float rad = max(pl.z, 24.0) * 1.25;
      if (dist_sq > rad * rad) continue;

      float flicker = 0.96 + 0.04 * sin(u_time_sec * 4.6 + float(i) * 1.9);
      float gain = min(pl.w, 1.2) * bloom_vis * flicker * bloom_env;

      float core  = exp(-dist_sq * (1.0 / 64.0)) * 0.16;
      float mid   = exp(-dist_sq * (1.0 / 420.0)) * 0.075;
      float outer = exp(-dist_sq * (1.0 / 1600.0)) * 0.025;

      vec3 custom_c = u_point_light_colors[i];
      vec3 c_core, c_mid, c_outer;
      if (custom_c.r + custom_c.g + custom_c.b > 0.05) {
        c_core = min(vec3(1.0), custom_c * 1.25 + vec3(0.22));
        c_mid = custom_c;
        c_outer = custom_c * 0.78;
      } else {
        c_core  = vec3(1.0, 0.9412, 0.7216);
        c_mid   = vec3(1.0, 0.7216, 0.3608);
        c_outer = vec3(0.98, 0.48, 0.20);
      }

      bloom_rgb_raw += (c_core * core + c_mid * mid + c_outer * outer) * gain;
      bloom_a_raw += (core + mid + outer) * gain;
    }

    if (bloom_a_raw > 0.002) {
      float bloom_a = bloom_a_raw / (1.0 + bloom_a_raw * 2.5);
      vec3 bloom_col = bloom_rgb_raw / max(bloom_a_raw, 0.0001);
      accum_rgb += bloom_col * bloom_a;
      accum_alpha += bloom_a;
    }
  }

  // 3. Soft Year-End Warm Floating Lanterns / Sparkles in Night mode
  if (night_w > 0.15 && bloom_env > 0.1) {
    vec2 px = floor(v_world_pos);
    float cell_sz = 46.0;
    vec2 drift_p = px + vec2(sin(u_time_sec * 0.42 + px.y * 0.02) * 5.0, u_time_sec * 7.5);
    vec2 cell = floor(drift_p / cell_sz);
    float rnd = hash12(cell + vec2(37.0, 81.0));
    if (rnd > 0.76) {
      float rnd2 = hash12(cell + vec2(11.0, 53.0));
      vec2 lpos = (cell + vec2(0.2 + rnd * 0.6, 0.2 + rnd2 * 0.6)) * cell_sz;
      float d = length(drift_p - lpos);
      float pulse = 0.65 + 0.35 * sin(u_time_sec * 2.6 + rnd * 19.0);
      float lantern_core = (1.0 - smoothstep(0.6, 2.2, d)) * 0.55;
      float lantern_halo = (1.0 - smoothstep(1.5, 6.5, d)) * 0.16;
      float la = (lantern_core + lantern_halo) * pulse * night_w * bloom_env;
      if (la > 0.002) {
        vec3 lcol = mix(vec3(1.0, 0.70, 0.32), vec3(1.0, 0.93, 0.70), smoothstep(0.0, 0.4, lantern_core));
        accum_rgb += lcol * la;
        accum_alpha += la;
      }
    }
  }

  if (accum_alpha < 0.002) discard;
  vec3 final_rgb = accum_rgb / max(accum_alpha, 0.0001);
  fragColor = vec4(clamp(final_rgb, 0.0, 1.0), clamp(accum_alpha, 0.0, 0.72));
}
`;

// ---------------------------------------------------------------------------
// Crisp Native-1:1 Scene Blit Shader (razor-sharp pixels at >=1x, 4-tap crisp SSAA at <1x!)
// Samples premultiplied-alpha `fboScene` (LINEAR) so transparent edges have ZERO dark halos.
// ---------------------------------------------------------------------------

export const SCENE_BLIT_FS = `#version 300 es
precision highp float;

uniform sampler2D u_scene_tex;
uniform vec2 u_scene_size;

in vec2 v_uv;
out vec4 fragColor;

vec4 sample_sharp_up(vec2 uv, vec2 tex_sz, vec2 fw) {
  // Exact sharp pixel-art UV filter (maps integer zooms to exact texel centers,
  // and keeps fractional zooms >1x razor-sharp with only 1-device-pixel anti-aliased edge).
  vec2 q = uv * tex_sz - 0.5;
  vec2 fl = floor(q);
  vec2 fr = fract(q);
  vec2 aa = clamp((fr - 0.5) / fw + 0.5, 0.0, 1.0);
  vec2 sharp_uv = (fl + aa + 0.5) / tex_sz;
  return texture(u_scene_tex, clamp(sharp_uv, vec2(0.0), vec2(1.0)));
}

vec4 sample_crisp_down(vec2 uv, vec2 tex_sz, vec2 fw) {
  // Rotated-grid 4-tap supersample over premultiplied native 1:1 scene buffer:
  // preserves 1px ink outlines & glowing night windows cleanly at 0.7x-0.95x overview
  // with zero dropped outlines or moire shimmer, plus subtle contrast-preserving crispness.
  vec2 inv = 1.0 / tex_sz;
  vec2 d1 = vec2( 0.28,  0.14) * fw * inv;
  vec2 d2 = vec2(-0.14,  0.28) * fw * inv;

  vec4 c0 = texture(u_scene_tex, clamp(uv, vec2(0.0), vec2(1.0)));
  vec4 s1 = texture(u_scene_tex, clamp(uv + d1, vec2(0.0), vec2(1.0)));
  vec4 s2 = texture(u_scene_tex, clamp(uv - d1, vec2(0.0), vec2(1.0)));
  vec4 s3 = texture(u_scene_tex, clamp(uv + d2, vec2(0.0), vec2(1.0)));
  vec4 s4 = texture(u_scene_tex, clamp(uv - d2, vec2(0.0), vec2(1.0)));

  vec4 avg4 = (s1 + s2 + s3 + s4) * 0.25;
  vec4 base = mix(avg4, c0, 0.42);

  // Subtle unsharp detail lift (strictly clamped to premultiplied alpha bounds so zero halos appear)
  vec4 sharp = base + (c0 - avg4) * 0.34;
  float a = clamp(base.a, 0.0, 1.0);
  vec3 rgb = clamp(sharp.rgb, vec3(0.0), vec3(a));
  return vec4(rgb, a);
}

void main() {
  vec2 tex_sz = max(u_scene_size, vec2(1.0));
  vec2 p = v_uv * tex_sz;
  vec2 fw = max(fwidth(p), vec2(0.0001));
  float max_fw = max(fw.x, fw.y);

  vec4 col;
  if (max_fw <= 1.02) {
    col = sample_sharp_up(v_uv, tex_sz, fw);
  } else if (max_fw >= 1.12) {
    col = sample_crisp_down(v_uv, tex_sz, fw);
  } else {
    float t = smoothstep(1.02, 1.12, max_fw);
    col = mix(sample_sharp_up(v_uv, tex_sz, fw), sample_crisp_down(v_uv, tex_sz, fw), t);
  }

  if (col.a < 0.001) discard;
  fragColor = col;
}
`;

// ---------------------------------------------------------------------------
// Dynamic Traffic, Glowing Timelapse Trails & Pedestrians Batch Shader
// ---------------------------------------------------------------------------

export const TRAFFIC_VS = `#version 300 es
precision highp float;

layout(location = 0) in vec2 a_pos;
layout(location = 1) in vec4 a_color;
layout(location = 2) in float a_glow;

uniform vec2 u_cam_pos;
uniform vec2 u_cam_scale;
uniform vec2 u_cam_offset;

out vec4 v_color;
out float v_glow;
out vec2 v_traffic_world;

void main() {
  vec2 ndc = (a_pos - u_cam_pos) * u_cam_scale + u_cam_offset;
  gl_Position = vec4(ndc, 0.0, 1.0);
  v_traffic_world = a_pos;
  v_color = a_color;
  v_glow = a_glow;
}
`;

export const TRAFFIC_FS = `#version 300 es
precision highp float;

in vec4 v_color;
in float v_glow;
in vec2 v_traffic_world;
uniform vec4 u_bridge_rect;
uniform sampler2D u_bridge_normal;
out vec4 fragColor;

void main() {
  if (v_color.a < 0.005) discard;
  // The arch and cables share a sprite with the road. Clip to its upward
  // facing deck, keeping the vertical shell in front of cars AND light trails.
  vec2 local = v_traffic_world - u_bridge_rect.xy;
  if (all(greaterThanEqual(local, vec2(0))) && all(lessThan(local, u_bridge_rect.zw))) {
    vec4 bridge = texelFetch(u_bridge_normal, ivec2(local), 0);
    if (bridge.a > 0.5 && bridge.g < 0.7) discard;
  }
  // Slightly boost luminous emissive streaks/headlights without clipping out warm hue
  vec3 rgb = v_color.rgb * (1.0 + 0.12 * v_glow);
  fragColor = vec4(clamp(rgb, 0.0, 1.0), clamp(v_color.a, 0.0, 1.0));
}
`;
