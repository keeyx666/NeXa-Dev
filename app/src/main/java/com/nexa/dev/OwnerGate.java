package com.nexa.dev;

/** Main-thread only. No grant is shared between activities or saved across process death. */
final class OwnerGate {
    private enum State { LOCKED, WAITING, WAITING_CREDENTIAL_RESULT, VERIFIED, DENIED }
    private State state = State.LOCKED;
    private long generation;

    long begin() {
        if (state != State.LOCKED) return 0;
        state = State.WAITING;
        return ++generation;
    }

    boolean awaitCredentialResult(long attempt) {
        if (state != State.WAITING || attempt != generation) return false;
        state = State.WAITING_CREDENTIAL_RESULT;
        return true;
    }

    long pendingCredentialAttempt() {
        return state == State.WAITING_CREDENTIAL_RESULT ? generation : 0;
    }

    boolean resolve(long attempt, boolean verified) {
        if (attempt != generation || (state != State.WAITING && state != State.WAITING_CREDENTIAL_RESULT)) {
            return false;
        }
        state = verified ? State.VERIFIED : State.DENIED;
        return true;
    }

    boolean verified() { return state == State.VERIFIED; }

    void background() {
        // The system PIN activity pauses this one. Preserve only that pending
        // request, not a verified grant or a cancelled in-app prompt.
        if (state != State.WAITING_CREDENTIAL_RESULT) lock();
    }

    void lock() { state = State.LOCKED; }
}
