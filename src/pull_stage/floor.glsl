// Kernels share pixel coordinates. Dispatch rounds up to whole workgroups.
layout(local_size_x = 16, local_size_y = 8) in;
#if defined(COMPOSE) || defined(BLOOM)
layout(rgba8, binding = 0) writeonly uniform image2D target;
#else
layout(rgba32f, binding = 0) writeonly uniform image2D target;
#endif
layout(binding = 0) uniform sampler2D src;
layout(binding = 1) uniform sampler2D second;
layout(binding = 2) uniform sampler2D third;
layout(binding = 3) uniform sampler2D fourth;
layout(binding = 4) uniform sampler2D fifth;
layout(binding = 5) uniform sampler2D sixth;
layout(binding = 6) uniform sampler2D terrain;
uniform float weights[57];

vec4 pixel(sampler2D source, ivec2 p) {
    return texelFetch(source, clamp(p, ivec2(0), textureSize(source, 0) - 1), 0);
}

#if defined(BLOOM_X) || defined(BLOOM)
// Match the Mitchell reconstruction used by the Skia screen pass.
float mitchell(float x) {
    float d = abs(x);
    if (d < 1.0) return ((21.0 * d - 36.0) * d * d + 16.0) / 18.0;
    return (((-7.0 * d + 36.0) * d - 60.0) * d + 32.0) / 18.0;
}
vec4 compute(ivec2 p, vec2 size) {
    vec2 pos = (vec2(p) + .5) * vec2(textureSize(src, 0)) / size - .5;
#ifdef BLOOM_X
    ivec2 axis = ivec2(1, 0);
    float f = fract(pos.x);
    ivec2 start = ivec2(int(floor(pos.x)), p.y);
#else
    ivec2 axis = ivec2(0, 1);
    float f = fract(pos.y);
    ivec2 start = ivec2(p.x, int(floor(pos.y)));
#endif
    vec4 light = vec4(0);
    for (int i = -1; i <= 2; ++i) light += pixel(src, start + i * axis) * mitchell(f - i);
#ifdef BLOOM_X
    return light;
#else
    vec3 base = pixel(second, p).rgb;
    return vec4(base + (1.0 - base) * clamp(light.rgb, 0.0, 1.0), 1.0);
#endif
}
#endif

#ifdef TERRAIN
float perlin(sampler2D lattice, vec2 uv, vec2 stepSize) {
    vec2 pos = uv / stepSize;
    ivec2 cell = ivec2(floor(pos));
    cell.x -= int(floor(-0.5 * imageSize(target).x / stepSize.x));
    vec2 d = fract(pos);
    vec2 f = d*d*d * (d*(6.0*d - 15.0) + 10.0);
    float a = dot(pixel(lattice, cell).xy, d);
    float b = dot(pixel(lattice, cell + ivec2(1,0)).xy, d - vec2(1,0));
    float c = dot(pixel(lattice, cell + ivec2(0,1)).xy, d - vec2(0,1));
    float e = dot(pixel(lattice, cell + ivec2(1,1)).xy, d - vec2(1,1));
    return mix(mix(a, b, f.x), mix(c, e, f.x), f.y);
}

vec4 compute(ivec2 p, vec2 size) {
    float depth = p.y / (size.y - 1.0);
    float perspective = 1.0 / (1.0 + 1.45 * depth);
    vec2 uv = vec2((p.x - size.x * .5) * perspective, p.y * perspective * 1.38);
    float basin = perlin(src, uv, vec2(162, 12));
    float uneven = perlin(second, uv, vec2(49, 3.6));
    float grit = perlin(third, uv, vec2(9, 1.1));
    float relief = basin + .32 * uneven + .085 * grit;
    float water = smoothstep(0.0, .115, .066 - .17 * depth - relief);
    return vec4(basin, uneven, grit, water);
}
#endif

float moisture(vec4 land) {
    return clamp((.39 - (land.x + .32 * land.y + .085 * land.z)) / .53, 0.0, 1.0);
}

#ifdef WARP
vec4 compute(ivec2 p, vec2 size) {
    vec4 land = pixel(second, p);
    float slope = (1.0 - land.w) * p.y / (size.y - 1.0);
    vec2 offset = vec2(land.y * 4.0, land.z) * slope;
    // Match the fractional precision of OpenCV INTER_LINEAR remapping.
    vec2 pos = roundEven((vec2(p) + offset) * 32.0) / 32.0;
    return textureLod(src, (pos + .5) / size, 0.0);
}
#endif

#ifdef AREA
vec4 compute(ivec2 p, vec2 size) {
    vec2 scale = vec2(textureSize(src, 0)) / size;
    vec2 low = vec2(p) * scale;
    vec2 high = low + scale;
    vec4 sum = vec4(0);
    for (int y = int(low.y); y < int(ceil(high.y)); ++y) {
        float dy = min(high.y, float(y + 1)) - max(low.y, float(y));
        for (int x = int(low.x); x < int(ceil(high.x)); ++x) {
            float dx = min(high.x, float(x + 1)) - max(low.x, float(x));
            sum += pixel(src, ivec2(x, y)) * (dx * dy);
        }
    }
    return sum / (scale.x * scale.y);
}
#endif

#ifdef BLUR
uniform ivec2 axis;
uniform int radius;
vec4 compute(ivec2 p, vec2 size) {
    vec4 sum = weights[0] * pixel(src, p);
    for (int i = 1; i <= radius; ++i) {
        sum += weights[i] * (pixel(src, p - i * axis) + pixel(src, p + i * axis));
    }
    return sum;
}
#endif

#ifdef RESOLVE
uniform float growth, horizon;
uniform int contact;
float plane(float ray) {
    float pitch = radians(25.0);
    return (cos(pitch) - ray * sin(pitch)) / (sin(pitch) + ray * cos(pitch));
}
vec4 compute(ivec2 p, vec2 size) {
    vec4 land = pixel(terrain, p);
    float rough = 1.0 - land.w;
    vec2 ray = (vec2(p) + vec2(-size.x * .5, horizon)) / 680.0;
    float travel = max(1.0 - plane(ray.y) / plane((contact + horizon) / 680.0), 0.0);
    float radius = growth * 680.0 * travel * length(vec3(ray, 1)) * (.09 + .12 * rough * rough);
    float damp = rough * smoothstep(.10, .68, moisture(land));
    radius = length(vec2(radius, (contact == 0 ? 9.0 : 3.0) * damp));
    vec2 uv = (vec2(p) + .5) / size;
    if (radius <= 2.0) return mix(pixel(src, p), pixel(second, p), radius / 2.0);
    if (radius <= 6.0) return mix(pixel(second, p), pixel(third, p), (radius - 2.0) / 4.0);
    vec4 mid = textureLod(fourth, uv, 0.0);
    if (radius <= 15.0) return mix(pixel(third, p), mid, (radius - 6.0) / 9.0);
    vec4 farLight = textureLod(fifth, uv, 0.0);
    if (radius <= 32.0) return mix(mid, farLight, (radius - 15.0) / 17.0);
    return mix(farLight, textureLod(sixth, uv, 0.0), min((radius - 32.0) / 28.0, 1.0));
}
#endif

#ifdef COMPOSE
float contactShadow(ivec2 p) {
    if (abs(p.y - FOOT) > 12) return 0.0;
    float occlusion = 0.0;
    for (int i = -14; i <= 14; ++i) {
        float alpha = 0.0;
        for (int y = FOOT; y < FOOT + 5; ++y) {
            alpha = max(alpha, pixel(fifth, ivec2(p.x + i, y)).a);
        }
        occlusion += weights[abs(i)] * alpha;
    }
    float delta = (p.y - FOOT) / 3.0;
    return occlusion * exp(-delta * delta);
}
vec4 compute(ivec2 p, vec2 size) {
    vec4 land = pixel(third, p);
    float depth = p.y / (size.y - 1.0);
    float water = land.w, rough = 1.0 - water;
    float moist = moisture(land);
    float damp = rough * smoothstep(.10, .68, moist);
    float dry = rough - damp;
    float hollow = clamp((.12 - land.x) / .42, 0.0, 1.0);
    float decay = pow(1.0 - (.88 - .18 * hollow * moist) * depth, 1.24);
    float grain = 2.8 * land.y + 2.0 * land.z;
    vec3 ground = (vec3(8, 7, 13) + grain) / 255.0;
    float spill = ((.10 + .20 * moist + .09 * land.y) * (1.0 - .72 * dry) + .14 * damp) * decay;
    float specular = (.09 * moist + .59 * water) * decay * (1.0 - .65 * rough);
    vec3 screen = pixel(src, p).rgb;
    vec3 rgb = mix(ground, screen, spill + (1.0 - spill) * specular);
    rgb += (pixel(fourth, p).rgb - screen) * (rough * spill * (1.0 - specular));
    float dist = max(p.y - FOOT, 0) / (size.y - 1.0 - FOOT);
    float strength = (.74 * water + .18 * moist + .38 * exp(-dist * 13.0)) * (1.0 - .75 * dist);
    strength *= 1.0 - .67 * damp - .90 * dry;
    vec4 feet = pixel(second, p);
    rgb += (feet.rgb - rgb * feet.a) * min(strength, .94);
    return vec4(rgb * (1.0 - .45 * contactShadow(p)), 1.0);
}
#endif

void main() {
    ivec2 p = ivec2(gl_GlobalInvocationID.xy);
    ivec2 size = imageSize(target);
    if (all(lessThan(p, size))) imageStore(target, p, compute(p, vec2(size)));
}
