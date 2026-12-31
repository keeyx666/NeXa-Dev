package com.nexa.dev;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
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

/** Password-protected, authenticated and bounded portable archive streams. */
final class EncryptedArchive {
    private static final byte[] MAGIC = "NEXAENC1".getBytes(StandardCharsets.US_ASCII);
    private static final int VERSION = 1;
    private static final int SALT_BYTES = 16;
    private static final int NONCE_BYTES = 12;
    private static final int TAG_BITS = 128;
    private static final int CHUNK_BYTES = 64 * 1024;
    private static final int PBKDF2_ROUNDS = 210_000;
    private static final long MAX_ARCHIVE_BYTES = 512L * 1024 * 1024;
    private static final SecureRandom RANDOM = new SecureRandom();

    private EncryptedArchive() { }

    static boolean validPassword(char[] password) {
        return password != null && password.length >= 12 && password.length <= 256;
    }

    static void clear(char[] password) {
        if (password != null) Arrays.fill(password, '\0');
    }

    static OutputStream encrypt(OutputStream output, char[] password) throws IOException {
        if (output == null || !validPassword(password)) throw new IOException("Invalid backup password");
        byte[] salt = new byte[SALT_BYTES];
        RANDOM.nextBytes(salt);
        try {
            SecretKeySpec key = derive(password, salt);
            DataOutputStream header = new DataOutputStream(output);
            header.write(MAGIC);
            header.writeByte(VERSION);
            header.write(salt);
            header.writeInt(CHUNK_BYTES);
            header.flush();
            return new EncryptingStream(output, key);
        } catch (GeneralSecurityException error) {
            throw new IOException("Cannot initialize encrypted backup", error);
        } finally {
            Arrays.fill(salt, (byte) 0);
        }
    }

    static InputStream decrypt(InputStream input, char[] password) throws IOException {
        if (input == null || !validPassword(password)) throw new IOException("Invalid backup password");
        DataInputStream header = new DataInputStream(input);
        byte[] magic = new byte[MAGIC.length];
        readFully(header, magic);
        if (!Arrays.equals(magic, MAGIC) || header.readUnsignedByte() != VERSION) {
            throw new IOException("Unsupported encrypted backup format");
        }
        byte[] salt = new byte[SALT_BYTES];
        try {
            readFully(header, salt);
            if (header.readInt() != CHUNK_BYTES) throw new IOException("Invalid encrypted backup parameters");
            SecretKeySpec key = derive(password, salt);
            return new DecryptingStream(input, key);
        } catch (GeneralSecurityException error) {
            throw new IOException("Cannot initialize encrypted backup", error);
        } finally {
            Arrays.fill(salt, (byte) 0);
        }
    }

    private static SecretKeySpec derive(char[] password, byte[] salt) throws GeneralSecurityException {
        PBEKeySpec spec = new PBEKeySpec(password, salt, PBKDF2_ROUNDS, 256);
        try {
            byte[] raw = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
            return new SecretKeySpec(raw, "AES");
        } finally {
            spec.clearPassword();
        }
    }

    private static byte[] aad(long index, int length, boolean last) {
        return ByteBuffer.allocate(13).putLong(index).putInt(length).put((byte) (last ? 1 : 0)).array();
    }

    private static byte[] seal(SecretKeySpec key, byte[] nonce, byte[] plain, long index, int length, boolean last)
            throws GeneralSecurityException {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, nonce));
        cipher.updateAAD(aad(index, length, last));
        return cipher.doFinal(plain);
    }

    private static byte[] open(SecretKeySpec key, byte[] nonce, byte[] cipherText, long index, int length, boolean last)
            throws GeneralSecurityException {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(TAG_BITS, nonce));
        cipher.updateAAD(aad(index, length, last));
        return cipher.doFinal(cipherText);
    }

    private static void readFully(InputStream input, byte[] target) throws IOException {
        int offset = 0;
        while (offset < target.length) {
            int count = input.read(target, offset, target.length - offset);
            if (count < 0) throw new IOException("Truncated encrypted backup");
            if (count == 0) continue;
            offset += count;
        }
    }

    private static final class EncryptingStream extends OutputStream {
        private final OutputStream output;
        private final SecretKeySpec key;
        private final ByteArrayOutputStream buffer = new ByteArrayOutputStream(CHUNK_BYTES);
        private long index;
        private long total;
        private boolean closed;

        EncryptingStream(OutputStream output, SecretKeySpec key) {
            this.output = output;
            this.key = key;
        }

        @Override public void write(int value) throws IOException {
            write(new byte[]{(byte) value}, 0, 1);
        }

        @Override public void write(byte[] bytes, int offset, int length) throws IOException {
            if (closed) throw new IOException("Backup stream closed");
            if (bytes == null || offset < 0 || length < 0 || offset > bytes.length - length) throw new IndexOutOfBoundsException();
            while (length > 0) {
                int room = CHUNK_BYTES - buffer.size();
                int count = Math.min(room, length);
                buffer.write(bytes, offset, count);
                offset += count;
                length -= count;
                if (buffer.size() == CHUNK_BYTES) flushChunk();
            }
        }

        private void flushChunk() throws IOException {
            byte[] plain = buffer.toByteArray();
            if (plain.length == 0) return;
            writeChunk(plain, false);
            buffer.reset();
            Arrays.fill(plain, (byte) 0);
        }

        private void writeChunk(byte[] plain, boolean last) throws IOException {
            if (plain.length > CHUNK_BYTES || total > MAX_ARCHIVE_BYTES - plain.length) throw new IOException("Backup too large");
            byte[] nonce = new byte[NONCE_BYTES];
            RANDOM.nextBytes(nonce);
            try {
                byte[] cipherText = seal(key, nonce, plain, index, plain.length, last);
                DataOutputStream data = new DataOutputStream(output);
                data.writeInt(last ? -1 : plain.length);
                data.write(nonce);
                data.write(cipherText);
                index++;
                total += plain.length;
            } catch (GeneralSecurityException error) {
                throw new IOException("Cannot encrypt backup record", error);
            } finally {
                Arrays.fill(nonce, (byte) 0);
            }
        }

        @Override public void flush() throws IOException { if (!closed) output.flush(); }

        @Override public void close() throws IOException {
            if (closed) return;
            closed = true;
            try {
                flushChunk();
                writeChunk(new byte[0], true);
                output.flush();
            } finally {
                Arrays.fill(key.getEncoded(), (byte) 0);
                output.close();
            }
        }
    }

    private static final class DecryptingStream extends InputStream {
        private final InputStream input;
        private final SecretKeySpec key;
        private ByteArrayInputStream current = new ByteArrayInputStream(new byte[0]);
        private long index;
        private long total;
        private boolean finished;
        private boolean closed;

        DecryptingStream(InputStream input, SecretKeySpec key) {
            this.input = input;
            this.key = key;
        }

        private boolean nextChunk() throws IOException {
            if (finished) return false;
            DataInputStream data = new DataInputStream(input);
            int length;
            try { length = data.readInt(); }
            catch (IOException error) { throw new IOException("Truncated encrypted backup", error); }
            if (length == 0 || length < -1 || length > CHUNK_BYTES || total > MAX_ARCHIVE_BYTES - Math.max(length, 0)) {
                throw new IOException("Invalid encrypted backup chunk");
            }
            boolean last = length == -1;
            int plainLength = last ? 0 : length;
            byte[] nonce = new byte[NONCE_BYTES];
            byte[] cipherText = new byte[plainLength + 16];
            try {
                readFully(data, nonce);
                readFully(data, cipherText);
                byte[] plain = open(key, nonce, cipherText, index, plainLength, last);
                if (plain.length != plainLength) throw new IOException("Invalid encrypted backup length");
                current = new ByteArrayInputStream(plain);
                index++;
                if (last) {
                    if (input.read() != -1) throw new IOException("Trailing encrypted backup data");
                    finished = true;
                } else total += plain.length;
                Arrays.fill(cipherText, (byte) 0);
                Arrays.fill(nonce, (byte) 0);
                return !last;
            } catch (GeneralSecurityException error) {
                throw new IOException("Wrong password or tampered encrypted backup", error);
            } finally {
                Arrays.fill(nonce, (byte) 0);
                Arrays.fill(cipherText, (byte) 0);
            }
        }

        @Override public int read() throws IOException {
            byte[] one = new byte[1];
            int count = read(one, 0, 1);
            return count < 0 ? -1 : one[0] & 0xff;
        }

        @Override public int read(byte[] bytes, int offset, int length) throws IOException {
            if (closed) throw new IOException("Backup stream closed");
            if (bytes == null || offset < 0 || length < 0 || offset > bytes.length - length) throw new IndexOutOfBoundsException();
            if (length == 0) return 0;
            while (current.available() == 0) {
                if (finished) return -1;
                if (!nextChunk()) {
                    if (finished) return -1;
                }
            }
            return current.read(bytes, offset, length);
        }

        @Override public void close() throws IOException {
            if (closed) return;
            closed = true;
            Arrays.fill(key.getEncoded(), (byte) 0);
            input.close();
        }
    }
}
