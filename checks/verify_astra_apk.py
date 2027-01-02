"""Audit an assembled private Astra test APK, not just source or an old build."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import zipfile


def require(test, message):
    if not test:
        raise ValueError(message)


def audit(apk, aapt, apksigner):
    info = subprocess.check_output([aapt,'dump','badging',str(apk)], text=True)
    require("package: name='com.nexa.dev.astra'" in info and "launchable-activity: name='com.nexa.dev.AstraActivity'" in info, 'wrong APK')
    require("minSdkVersion:'28'" in info and "targetSdkVersion:'35'" in info, 'SDK mismatch')
    require("native-code: 'arm64-v8a'" in info, 'ABI mismatch')
    require('application-debuggable' not in info, 'debuggable app')
    perms = re.findall(r"^uses-permission[^:]*: name='([^']+)'", info, re.MULTILINE)
    require(perms == ['android.permission.USE_BIOMETRIC'], 'unexpected permission')
    tree = subprocess.check_output([aapt,'dump','xmltree',str(apk),'--file','AndroidManifest.xml'],text=True)
    for flag in ('usesCleartextTraffic','allowBackup'):
        require(re.search('android:' + flag + r'\([^)]*\)=false\b', tree), 'manifest flag: '+flag)
    with zipfile.ZipFile(apk) as bundle:
        entries = bundle.namelist()
        require(len(set(entries)) == len(entries), 'duplicate paths')
        for filename in ('libjllama.so','libllama.so','libggml.so','libsqlcipher.so','libggml-cpu-android_armv8.0_1.so'):
            require('lib/arm64-v8a/'+filename in entries, 'missing library: '+filename)
        require(not any(p.endswith(('libggml-rpc.so','.jks','.env','.pem','.p12','.key')) for p in entries), 'forbidden entry')
        dex = [bundle.read(p) for p in entries if re.match(r'^classes\d*\.dex$',p)]
        require(any(b'Lcom/nexa/dev/AstraEngine;' in d for d in dex), 'no engine')
        for identifier in (b'Lcom/nexa/dev/GatewayClient;', b'Lcom/nexa/dev/GatewayJobClient;',b'Lcom/nexa/dev/ChatGateway;', b'api.hainexa.com', b'api.openai.com', b'lucif.ai'):
            require(all(identifier not in d for d in dex), 'unexpected provider in dex')
        model = bundle.getinfo('assets/Qwen3-0.6B-Q8_0.gguf')
        require(model.file_size == 639446688 and model.compress_type == zipfile.ZIP_STORED, 'model size or compression')
        with bundle.open(model) as source:
            digest = hashlib.file_digest(source,'sha256').hexdigest()
        require(digest == '9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031', 'model SHA-256 mismatch')
        require('assets/Qwen3-0.6B-LICENSE.txt' in entries, 'missing license')
    verified = subprocess.check_output([apksigner,'verify','--verbose','--print-certs',str(apk)], text=True)
    require('Verified using v2 scheme (APK Signature Scheme v2): true' in verified, 'missing v2 signature')
    print('Verified: com.nexa.dev.astra; arm64-v8a; API 28+; only USE_BIOMETRIC; no backup, no cleartext, no gateway classes.')
    print('Bundled Qwen3 SHA-256:',digest)
    print('\n'.join(s for s in verified.splitlines() if s.startswith(('Verified using v2','Verified using v3 ','Signer #1 certificate DN:'))))
    with apk.open('rb') as stream:
        print('APK bytes:',apk.stat().st_size,'SHA-256:',hashlib.file_digest(stream,'sha256').hexdigest())


if __name__ == '__main__':
    audit(Path(sys.argv[1]),sys.argv[2],sys.argv[3])
