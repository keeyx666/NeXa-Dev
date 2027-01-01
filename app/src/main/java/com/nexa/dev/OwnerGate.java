package com.nexa.dev;

/** Main-thread only. No grant is shared between activities or saved across process death. */
final class OwnerGate {
    private enum State { LOCKED, WAITING, VERIFIED, DENIED }
    private State state = State.LOCKED;
    private long generation;

    long begin() {
        if (state != State.LOCKED) return 0;
        state = State.WAITING;
        return ++generation;
    }

    boolean resolve(long attempt, boolean verified) {
        if (state != State.WAITING || attempt != generation) return false;
        state = verified ? State.VERIFIED : State.DENIED;
        return true;
    }

    boolean verified() { return state == State.VERIFIED; }

    void lock() { state = State.LOCKED; }
}
