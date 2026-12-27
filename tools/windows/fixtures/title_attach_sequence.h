/* Two-module lifecycle for a caller with a verified guest-call boundary.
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

/* Access is serialized by the caller. busy also rejects recursive attach
 * or detach initiated by a callback in the same session. */
static int title_attach_pair(TitleAttachPair *pair, TitleAttachCall call, void *context) {
    if (pair->busy || pair->state[0] != TITLE_BOUND || pair->state[1] != TITLE_BOUND) return 0;
    pair->busy = 1;
    for (unsigned i = 0; i < 2; ++i) {
        pair->state[i] = TITLE_ATTACHING;
        enum TitleAttachResult result = call(context, i, TITLE_PROCESS_ATTACH);
        if (result != TITLE_ACCEPTED) {
            pair->state[i] = TITLE_FAILED;
            if (result == TITLE_STOPPED) {
                /* The supervisor has ended guest execution. The caller
                 * releases host resources without invoking guest callbacks. */
                pair->state[1 - i] = TITLE_UNLOADED;
            } else if (i) {
                pair->state[0] = TITLE_UNLOADED;
                call(context, 0, TITLE_PROCESS_DETACH);
            }
            pair->busy = 0;
            return 0;
        }
        pair->state[i] = TITLE_ATTACHED;
    }
    pair->busy = 0;
    return 1;
}

static int title_detach_pair(TitleAttachPair *pair, TitleAttachCall call, void *context) {
    if (pair->busy || pair->state[0] != TITLE_ATTACHED || pair->state[1] != TITLE_ATTACHED) return 0;
    pair->busy = 1;
    for (unsigned i = 2; i > 0; --i) {
        pair->state[i - 1] = TITLE_UNLOADED;
        /* Windows ignores a detach BOOL. A supervisor stop ends the session. */
        if (call(context, i - 1, TITLE_PROCESS_DETACH) == TITLE_STOPPED) {
            pair->state[0] = TITLE_UNLOADED;
            pair->busy = 0;
            return 0;
        }
    }
    pair->busy = 0;
    return 1;
}
