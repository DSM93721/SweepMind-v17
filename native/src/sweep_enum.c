#include <stdint.h>
#include <string.h>

/* Exact-equivalent port of v11_belief._enumerate_component (DFS + unit propagation).
   masks/needs are over m bits (m <= 64). Returns number of assignments, or -1 if the
   node limit is exceeded. */

static int LIMIT; static int M; static int NCONS;
static const uint64_t *CM; static const uint8_t *CN;
static uint64_t *OUT_M; static uint8_t *OUT_K; static int *HIST;
static int nout; static int nodes; static int over;
static int freq[64];

static inline int pc(uint64_t x){ return __builtin_popcountll(x); }

static int propagate(uint64_t ones, uint64_t zero, uint64_t *o_ones, uint64_t *o_zero){
    uint64_t assigned = ones | zero;
    int changed = 1;
    while(changed){
        changed = 0;
        for(int ci=0; ci<NCONS; ci++){
            uint64_t mask = CM[ci];
            int need = CN[ci];
            int o = pc(mask & ones);
            int a = pc(mask & assigned);
            int un = pc(mask) - a;
            int rem = need - o;
            if(rem < 0 || rem > un) return 0;
            if(un && (rem == 0 || rem == un)){
                uint64_t ub = mask & ~assigned;
                if(rem == un) ones |= ub; else zero |= ub;
                assigned = ones | zero;
                changed = 1;
            }
        }
    }
    *o_ones = ones; *o_zero = zero;
    return 1;
}

static void dfs(uint64_t ones, uint64_t zero){
    if(over) return;
    nodes++;
    if(nodes > LIMIT){ over = 1; return; }
    uint64_t o_ones, o_zero;
    if(!propagate(ones, zero, &o_ones, &o_zero)) return;
    ones = o_ones; zero = o_zero;
    uint64_t assigned = ones | zero;
    /* choose branch constraint: min (slack, un_count) */
    int best_slack = 0, best_un = 0; uint64_t best_mask = 0; int have = 0;
    for(int ci=0; ci<NCONS; ci++){
        uint64_t mask = CM[ci];
        uint64_t un = mask & ~assigned;
        if(un){
            int o = pc(mask & ones);
            int need = CN[ci];
            int rem = need - o;
            int unn = pc(un);
            int slack = (rem < unn - rem) ? rem : (unn - rem);
            if(!have || slack < best_slack || (slack == best_slack && unn < best_un)){
                best_slack = slack; best_un = unn; best_mask = un; have = 1;
            }
        }
    }
    if(!have){
        uint64_t unassigned = ((M >= 64) ? ~0ULL : ((1ULL << M) - 1)) & ~assigned;
        int base = pc(ones);
        if(unassigned){
            int nu = pc(unassigned);
            if(nu > 18){ over = 2; return; } /* >18 free vars: caller falls back */
            for(uint32_t sub = 0; sub < (1u << nu); sub++){
                if(nout >= LIMIT){ over = 1; return; }
                int k = base + __builtin_popcount(sub);
                uint64_t mk = ones;
                uint64_t tmp = unassigned;
                int bit = 0;
                while(tmp){
                    int i = __builtin_ctzll(tmp);
                    if((sub >> bit) & 1u) mk |= (1ULL << i);
                    tmp &= tmp - 1; bit++;
                }
                OUT_M[nout] = mk; OUT_K[nout] = (uint8_t)k; nout++;
                HIST[k]++;
            }
        } else {
            if(nout >= LIMIT){ over = 1; return; }
            OUT_M[nout] = ones; OUT_K[nout] = (uint8_t)base; nout++;
            HIST[base]++;
        }
        return;
    }
    /* pick var in best_mask with max freq (first-max) */
    int bv = -1; int bf = -1;
    uint64_t tmp = best_mask;
    while(tmp){
        int i = __builtin_ctzll(tmp);
        if(freq[i] > bf){ bf = freq[i]; bv = i; }
        tmp &= tmp - 1;
    }
    dfs(ones | (1ULL << bv), zero);
    dfs(ones, zero | (1ULL << bv));
}

/* Returns nout (>=0) or -1. masks_out/k_out have room for LIMIT entries. hist_out is int[M+1]. */
int sweep_enum_comp(uint64_t *masks_out, uint8_t *k_out, int *hist_out, int *nodes_out,
                    int m, int ncons, const uint64_t *cmasks, const uint8_t *cneeds, int limit){
    M = m; NCONS = ncons; CM = cmasks; CN = cneeds;
    OUT_M = masks_out; OUT_K = k_out; HIST = hist_out; LIMIT = limit;
    nout = 0; nodes = 0; over = 0;
    memset(freq, 0, sizeof(freq));
    memset(hist_out, 0, sizeof(int) * (m + 1));
    for(int ci=0; ci<ncons; ci++){
        uint64_t mask = cmasks[ci];
        uint64_t tmp = mask;
        while(tmp){ int i = __builtin_ctzll(tmp); freq[i]++; tmp &= tmp - 1; }
    }
    dfs(0, 0);
    *nodes_out = nodes;
    if(over) return -1;
    return nout;
}