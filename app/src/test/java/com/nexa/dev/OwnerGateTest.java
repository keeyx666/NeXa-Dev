package com.nexa.dev;

import org.junit.Test;
import static org.junit.Assert.*;

public final class OwnerGateTest {
    @Test public void onlyARealPendingAttemptCanUnlock() {
        OwnerGate gate = new OwnerGate();
        assertFalse(gate.verified());
        assertFalse(gate.resolve(0, true));
        long first = gate.begin();
        assertNotEquals(0, first);
        assertEquals(0, gate.begin());
        assertFalse(gate.resolve(first + 1, true));
        assertFalse(gate.verified());
        assertTrue(gate.resolve(first, true));
        assertTrue(gate.verified());
        assertFalse(gate.resolve(first, true));
        assertFalse(new OwnerGate().verified());
    }

    @Test public void cancellationIsTerminalUntilExplicitRetry() {
        OwnerGate gate = new OwnerGate();
        long attempt = gate.begin();
        assertTrue(gate.resolve(attempt, false));
        assertFalse(gate.verified());
        assertEquals(0, gate.begin());
        assertFalse(gate.resolve(attempt, true));
        gate.lock();
        assertTrue(gate.resolve(gate.begin(), true));
    }

    @Test public void backgroundLockRejectsLateCallbacksAndDoesNotRestoreAccess() {
        OwnerGate gate = new OwnerGate();
        long first = gate.begin();
        gate.background();
        long second = gate.begin();
        assertFalse(gate.resolve(first, true));
        assertFalse(gate.verified());
        assertTrue(gate.resolve(second, true));
        gate.background();
        assertFalse(gate.verified());
        assertFalse(gate.resolve(second, true));
    }

    @Test public void systemCredentialActivityPausesWithoutUnlockingOrDiscardingItsResult() {
        OwnerGate gate = new OwnerGate();
        long attempt = gate.begin();
        assertFalse(gate.awaitCredentialResult(attempt + 1));
        assertTrue(gate.awaitCredentialResult(attempt));
        gate.background();
        assertFalse(gate.verified());
        assertEquals(0, gate.begin());
        assertEquals(attempt, gate.pendingCredentialAttempt());
        assertTrue(gate.resolve(gate.pendingCredentialAttempt(), true));
        assertEquals(0, gate.pendingCredentialAttempt());
        assertTrue(gate.verified());
        gate.background();
        assertFalse(gate.verified());
        assertFalse(gate.resolve(attempt, true));
    }

    @Test public void cancelledOrDestroyedCredentialAttemptCannotUnlock() {
        OwnerGate gate = new OwnerGate();
        long cancelled = gate.begin();
        assertTrue(gate.awaitCredentialResult(cancelled));
        gate.background();
        assertTrue(gate.resolve(cancelled, false));
        assertFalse(gate.verified());
        assertEquals(0, gate.pendingCredentialAttempt());
        assertFalse(gate.resolve(cancelled, true));
        gate.lock();
        long destroyed = gate.begin();
        assertTrue(gate.awaitCredentialResult(destroyed));
        gate.lock();
        assertEquals(0, gate.pendingCredentialAttempt());
        assertFalse(gate.resolve(destroyed, true));
    }
}
