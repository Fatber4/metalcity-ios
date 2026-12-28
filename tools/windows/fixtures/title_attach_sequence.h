#pragma once
/* Ordered module lifecycle for a caller with a verified guest-call boundary.
 * Mirrors native/run.rs::run_entry_with_qos in BareMetalVI-iOS.
 * The callback owns execution limits, TLS and guest context setup. */
enum TitleAttachState { TITLE_BOUND, TITLE_ATTACHING, TITLE_ATTACHED, TITLE_FAILED, TITLE_UNLOADED };
enum TitleAttachReason { TITLE_PROCESS_DETACH = 0, TITLE_PROCESS_ATTACH = 1 };
enum TitleAttachResult { TITLE_REJECTED, TITLE_ACCEPTED, TITLE_STOPPED };
typedef enum TitleAttachResult (*TitleAttachCall)(void *context, unsigned module,
                                                enum TitleAttachReason reason);

typedef struct {
    enum TitleAttachState state[2]; /* dependency, primary */
    int busy;
} TitleAttachPair;

static void title_discard_attached(enum TitleAttachState *state, unsigned count) {
    for (unsigned i = 0; i < count; ++i)
        if (state[i] != TITLE_FAILED) state[i] = TITLE_UNLOADED;
}

static int title_rollback_sequence(enum TitleAttachState *state, unsigned completed,
                                   TitleAttachCall call, void *context) {
    while (completed) {
        unsigned i = --completed;
        state[i] = TITLE_UNLOADED;
        if (call(context, i, TITLE_PROCESS_DETACH) == TITLE_STOPPED) {
            title_discard_attached(state, completed);
            return 0;
        }
    }
    return 1;
}

/* Access is serialized. Array indices follow the dependency plan and the
 * callback maps each index to a registered module. An image without a PE
 * entry can return TITLE_ACCEPTED after any required TLS callbacks. */
static int title_attach_sequence(enum TitleAttachState *state, unsigned count, int *busy,
                                 TitleAttachCall call, void *context) {
    if (*busy || !count || count > 32) return 0;
    for (unsigned i = 0; i < count; ++i)
        if (state[i] != TITLE_BOUND) return 0;
    *busy = 1;
    for (unsigned i = 0; i < count; ++i) {
        state[i] = TITLE_ATTACHING;
        enum TitleAttachResult result = call(context, i, TITLE_PROCESS_ATTACH);
        if (result != TITLE_ACCEPTED) {
            state[i] = TITLE_FAILED;
            if (result == TITLE_STOPPED) {
                title_discard_attached(state, count);
            } else if (!title_rollback_sequence(state, i, call, context)) {
                title_discard_attached(state, count);
            }
            *busy = 0;
            return 0;
        }
        state[i] = TITLE_ATTACHED;
    }
    *busy = 0;
    return 1;
}

static int title_detach_sequence(enum TitleAttachState *state, unsigned count, int *busy,
                                 TitleAttachCall call, void *context) {
    if (*busy || !count || count > 32) return 0;
    for (unsigned i = 0; i < count; ++i)
        if (state[i] != TITLE_ATTACHED) return 0;
    *busy = 1;
    int success = title_rollback_sequence(state, count, call, context);
    *busy = 0;
    return success;
}

static int title_attach_pair(TitleAttachPair *pair, TitleAttachCall call, void *context) {
    return title_attach_sequence(pair->state, 2, &pair->busy, call, context);
}

static int title_detach_pair(TitleAttachPair *pair, TitleAttachCall call, void *context) {
    return title_detach_sequence(pair->state, 2, &pair->busy, call, context);
}
