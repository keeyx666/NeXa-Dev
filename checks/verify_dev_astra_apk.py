"""Audit the actual integrated NeXa Dev APK independently of the standalone app."""
from hashlib import file_digest, sha256
from pathlib import Path
import re
import struct
import subprocess
import sys
import zipfile


def require(value, what):
    if not value:
        raise ValueError(what)


def inheritance(dex):
    # Read class_defs, not just strings (which can be dead references).
    require(dex[:4] == b'dex\n', 'invalid DEX')
    def u32(pos):
        return struct.unpack_from('<I', dex, pos)[0]
    def type_name(index):
        if index == 0xffffffff:
            return None
        string_id = u32(u32(68) + 4 * index)
        ptr = u32(u32(60) + 4 * string_id)
        while dex[ptr] & 0x80:
            ptr += 1
        return dex[ptr+1:dex.index(b'\0', ptr+1)]
    for n in range(u32(96)):
        offset = u32(100) + n * 32
        yield type_name(u32(offset)), type_name(u32(offset+8))


def cert(apksigner, file):
    report = subprocess.check_output([apksigner, 'verify', '--verbose', '--print-certs', str(file)], text=True)
    require('Verified using v2 scheme (APK Signature Scheme v2): true' in report, 'signature v2 required')
    signers = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-f]{64})$', report, re.M)
    require(len(signers) == 1, 'expected one signing identity')
    return signers[0]


def audit(apk, aapt, signer, previous):
    meta = subprocess.check_output([aapt, 'dump', 'badging', str(apk)], text=True)
    for field in ["package: name='com.nexa.dev'", "launchable-activity: name='com.nexa.dev.ChatActivity'",
                  "application-label:'NeXa Dev'", "minSdkVersion:'28'", "targetSdkVersion:'35'", "native-code: 'arm64-v8a'"]:
        require(field in meta, field)
    require('application-debuggable' not in meta, 'debuggable')
    perms = re.findall(r"^uses-permission[^:]*: name='([^']+)'", meta, re.M)
    require(perms == ['android.permission.USE_BIOMETRIC'], 'permissions: ' + str(perms))
    xml = subprocess.check_output([aapt, 'dump', 'xmltree', str(apk), '--file', 'AndroidManifest.xml'], text=True)
    for flag in ('usesCleartextTraffic', 'allowBackup'):
        require(re.search('android:' + flag + r'\([^)]*\)=false\b', xml), flag)
    require(len(re.findall(r'android:exported\([^)]*\)=true\b', xml)) == 1, 'exported components')
    with zipfile.ZipFile(apk) as z:
        entries = z.namelist()
        require(len(set(entries)) == len(entries), 'duplicate paths')
        for lib in ['libjllama.so','libllama.so','libggml.so','libsqlcipher.so','libggml-cpu-android_armv8.0_1.so']:
            require('lib/arm64-v8a/' + lib in entries, lib)
        require(not any(p.endswith(('libggml-rpc.so','.jks','.env','.pem','.p12','.key','rikka-lokal.txt')) for p in entries), 'unsafe entry')
        classes = {}
        state = set()
        for name in entries:
            if not re.fullmatch(r'classes\d*\.dex', name):
                continue
            data = z.read(name)
            classes.update(inheritance(data))
            state.update(db for db in [b'astra_chat.db', b'astra_studio.db'] if db in data)
            require(all(x not in data.lower() for x in [b'lucif.ai', b'local/qwen2.5-coder-14b-instruct', b'api.anthropic.com']), 'old provider')
        def desc(name):
            return ('Lcom/nexa/dev/' + name + ';').encode('ascii')
        require(classes.get(desc('ChatActivity')) == desc('AstraActivity'), 'not the embedded chat')
        require(classes.get(desc('AstraActivity')) == desc('OwnerAccess'), 'owner check missing')
        require(desc('ChatGateway') not in classes, 'unexpected gateway selector')
        for cls in ['AstraEngine','AstraPrompt','AstraModelFile','ChatArchive','StudioActivity','OwnerActivity','AgentEngineActivity','ChatBackupActivity']:
            require(desc(cls) in classes, 'absent: ' + cls)
        require(len(state) == 2, 'separate local vaults required')
        gguf = z.getinfo('assets/Qwen3-0.6B-Q8_0.gguf')
        require(gguf.file_size == 639446688 and gguf.compress_type == zipfile.ZIP_STORED, 'GGUF size/compression')
        with z.open(gguf) as source:
            require(file_digest(source, 'sha256').hexdigest() == '9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031', 'model digest')
        require(sha256(z.read('assets/Qwen3-0.6B-LICENSE.txt')).hexdigest() == '5de36594c10839788a8c589443a8ef9d8b8d17c65a1b5807206ae037fc36c6bd', 'license')
    current = cert(signer, apk)
    require(current == cert(signer, previous), 'signer differs from reference APK')
    print('NeXa Dev / ChatActivity -> AstraActivity -> OwnerAccess; ARM64, API 28+, USE_BIOMETRIC only; no backup, no cleartext.')
    print('Embedded Qwen3 0.6B Q8_0 + license verified. v2 reference certificate matches:', current)
    with apk.open('rb') as f:
        print('APK bytes:', apk.stat().st_size, 'SHA-256:', file_digest(f, 'sha256').hexdigest())


if __name__ == '__main__':
    audit(Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4]))
