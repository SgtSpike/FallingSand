// Shared by every shader.  sim.py fills in the names between at-signs.
#define EMPTY 0
#define SAND 1
#define WATER 2
#define STONE 3
#define GOLD 4
#define ANTIGRAV 5
#define BEES 6
#define STYROFOAM 7

#define HIST 8                      // remembered contacts per grain
const float BOX = @BOX@;            // inner side of the frame
const float LIM = BOX * 0.5;
const float D = @D@;                // mean grain diameter
const float CELL = @CELL@;
const int NG = @NG@;                // cells per side
const int CAP = @CAP@;              // particle capacity
const float H = 2.3 * D;            // water smoothing length

layout(std430, binding = 12) buffer From_ { int from[]; };   // where a sorted particle was before the sort

struct Hist { int id[HIST]; float xi[HIST]; };

// State lives in A.  Each substep sorts A into B by cell, then solves B into A.
layout(std430, binding = 0) buffer Apos_ { vec4 Apos[]; };   // position, previous position
layout(std430, binding = 1) buffer Avel_ { vec2 Avel[]; };   // velocity against the room
layout(std430, binding = 2) buffer Aatt_ { vec4 Aatt[]; };   // radius, type + seed, wetness or foam, heading (bees) or contacts (grains)
layout(std430, binding = 3) buffer Hout_ { Hist histOut[]; };
layout(std430, binding = 4) buffer Bpos_ { vec4 Bpos[]; };
layout(std430, binding = 5) buffer Batt_ { vec4 Batt[]; };
layout(std430, binding = 6) buffer Hin_  { Hist histIn[]; };   // swapped with histOut every substep
layout(std430, binding = 7) buffer Slot_ { ivec2 slot[]; };  // cell, place within the cell
layout(std430, binding = 8) buffer Lam_  { float lam[]; };
layout(std430, binding = 9) buffer Start_ { int start[]; };  // first particle of each cell
layout(std430, binding = 10) buffer Cnt_ { int cnt[]; };
layout(std430, binding = 11) buffer Meta_ { int count; int row[]; };

int typeOf(vec4 att) { return int(att.y); }

ivec2 cellOf(vec2 p) { return clamp(ivec2(floor((p + LIM) / CELL)), ivec2(0), ivec2(NG - 1)); }

uint hashu(uint x) {
    x = x * 747796405u + 2891336453u;
    x = ((x >> ((x >> 28u) + 4u)) ^ x) * 277803737u;
    return (x >> 22u) ^ x;
}
float rnd(inout uint s) { s = hashu(s); return float(s >> 8) / 16777216.0; }
