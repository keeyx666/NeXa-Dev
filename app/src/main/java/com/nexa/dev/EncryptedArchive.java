package com.nexa.dev;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** Portable v1 archive. Wrappers do not own the underlying document stream. */
final class EncryptedArchive {
    private static final byte[] MAGIC = "NEXAENC1".getBytes(StandardCharsets.US_ASCII);
    private static final int CHUNK = 64 * 1024;
    private static final long LIMIT = 512L * 1024 * 1024;
    private static final int TAG = 16, END = -1;
    private static final SecureRandom RANDOM = new SecureRandom();

    private EncryptedArchive() { }

    static boolean validPassword(char[] password) {
        return password != null && password.length >= 12 && password.length <= 256;
    }

    static void clear(char[] password) {
        if (password != null) Arrays.fill(password, '\0');
    }

    private static byte[] derive(char[] password, byte[] salt) throws IOException {
        if (!validPassword(password)) throw new IOException("Invalid backup password length");
        PBEKeySpec spec = new PBEKeySpec(password, salt, 210_000, 256);
        try {
            return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
        } catch (GeneralSecurityException error) {
            throw new IOException("Backup encryption unavailable", error);
        } finally { spec.clearPassword(); }
    }

    static Writer encrypt(OutputStream output, char[] password) throws IOException {
        byte[] salt = new byte[16];
        RANDOM.nextBytes(salt);
        byte[] key = derive(password, salt);
        DataOutputStream out = new DataOutputStream(output);
        try {
            out.write(MAGIC);
            out.writeByte(1);
            out.write(salt);
            out.writeInt(CHUNK);
            return new Writer(out, key);
        } catch (IOException | RuntimeException error) {
            Arrays.fill(key, (byte) 0);
            throw error;
        }
    }

    static InputStream decrypt(InputStream input, char[] password) throws IOException {
        DataInputStream in = new DataInputStream(input);
        byte[] magic = new byte[MAGIC.length], salt = new byte[16];
        in.readFully(magic);
        if (!Arrays.equals(MAGIC, magic) || in.readUnsignedByte() != 1) {
            throw new IOException("Unsupported backup format");
        }
        in.readFully(salt);
        if (in.readInt() != CHUNK) throw new IOException("Invalid backup parameters");
        return new Reader(in, derive(password, salt));
    }

    private static byte[] crypt(int mode, byte[] key, byte[] nonce, long seq, int size,
                                boolean end, byte[] bytes, int count) throws IOException {
        try {
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(mode, new SecretKeySpec(key, "AES"), new GCMParameterSpec(TAG * 8, nonce));
            cipher.updateAAD(ByteBuffer.allocate(13).putLong(seq).putInt(size).put((byte) (end ? 1 : 0)).array());
            return cipher.doFinal(bytes, 0, count);
        } catch (GeneralSecurityException error) {
            throw new IOException("Cannot authenticate backup segment", error);
        }
    }

    static final class Writer extends OutputStream {
        private final DataOutputStream out;
        private final byte[] key, buffer = new byte[CHUNK];
        private int used;
        private long seq, accepted;
        private boolean stopped, closed;

        private Writer(DataOutputStream out, byte[] key) {
            this.out = out;
            this.key = key;
        }

        @Override public void write(int value) throws IOException { write(new byte[]{(byte) value}, 0, 1); }

        @Override public void write(byte[] bytes, int offset, int length) throws IOException {
            if (offset < 0 || length < 0 || offset > bytes.length - length) throw new IndexOutOfBoundsException();
            requireOpen();
            try {
                if (length > LIMIT - accepted) throw new IOException("Backup size limit");
                accepted += length;
                while (length > 0) {
                    int n = Math.min(length, CHUNK - used);
                    System.arraycopy(bytes, offset, buffer, used, n);
                    used += n;
                    offset += n;
                    length -= n;
                    if (used == CHUNK) emit(false);
                }
            } catch (IOException | RuntimeException error) {
                stopped = true;
                throw error;
            }
        }

        private void requireOpen() throws IOException {
            if (stopped || closed) throw new IOException("Backup writer is not open");
        }

        private void emit(boolean end) throws IOException {
            byte[] nonce = new byte[12];
            RANDOM.nextBytes(nonce);
            byte[] sealed = crypt(Cipher.ENCRYPT_MODE, key, nonce, seq, used, end, buffer, used);
            out.writeInt(end ? END : used);
            out.write(nonce);
            out.write(sealed);
            seq++;
            Arrays.fill(buffer, 0, used, (byte) 0);
            used = 0;
        }

        @Override public void flush() throws IOException {
            requireOpen();
            try { out.flush(); }
            catch (IOException | RuntimeException error) { stopped = true; throw error; }
        }

        /** Called exactly once, only after the JSONL writer completed successfully. */
        void finish() throws IOException {
            requireOpen();
            stopped = true;
            if (used > 0) emit(false);
            emit(true);
            out.flush();
        }

        @Override public void close() {
            closed = true;
            Arrays.fill(buffer, (byte) 0);
            Arrays.fill(key, (byte) 0);
        }
    }

    private static final class Reader extends InputStream {
        private final DataInputStream in;
        private final byte[] key;
        private byte[] block = new byte[0];
        private int position;
        private long seq, decoded;
        private boolean shortBlock, done, failed, closed;

        private Reader(DataInputStream in, byte[] key) {
            this.in = in;
            this.key = key;
        }

        private void refill() throws IOException {
            Arrays.fill(block, (byte) 0);
            int length = in.readInt();
            boolean end = length == END;
            if (!end && (length < 1 || length > CHUNK || length > LIMIT - decoded || shortBlock)) {
                throw new IOException("Invalid backup segment length");
            }
            int size = end ? 0 : length;
            byte[] nonce = new byte[12], sealed = new byte[size + TAG];
            in.readFully(nonce);
            in.readFully(sealed);
            block = crypt(Cipher.DECRYPT_MODE, key, nonce, seq++, size, end, sealed, sealed.length);
            if (block.length != size) throw new IOException("Invalid decrypted segment length");
            if (end && in.read() != -1) throw new IOException("Trailing backup data");
            decoded += size;
            shortBlock = size < CHUNK;
            position = 0;
            done = end;
        }

        @Override public int read(byte[] bytes, int offset, int length) throws IOException {
            if (offset < 0 || length < 0 || offset > bytes.length - length) throw new IndexOutOfBoundsException();
            if (closed || failed) throw new IOException("Backup reader is not open");
            if (length == 0) return 0;
            if (done) return -1;
            try { if (position == block.length) refill(); }
            catch (IOException | RuntimeException error) { failed = true; throw error; }
            if (done) return -1;
            int n = Math.min(length, block.length - position);
            System.arraycopy(block, position, bytes, offset, n);
            position += n;
            return n;
        }

        @Override public int read() throws IOException {
            byte[] single = new byte[1];
            return read(single, 0, 1) == -1 ? -1 : single[0] & 255;
        }

        @Override public void close() {
            closed = true;
            Arrays.fill(block, (byte) 0);
            Arrays.fill(key, (byte) 0);
        }
    }
}
