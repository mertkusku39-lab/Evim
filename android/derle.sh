#!/bin/bash
# Koy telefonu baslaticisini derler: bash android/derle.sh <android.jar (API 29)> <dx.jar> <imza.jks> <imza sifresi dosyasi>
# apt: aapt zipalign apksigner; dx: com.jakewharton.android.repackaged:dalvik-dx; kaynaklar icin android-sdk-platform-23
set -e
cd "$(dirname "$0")/baslatici"; O=$(mktemp -d); RES=/usr/lib/android-sdk/platforms/android-23/android.jar
aapt package -f -m -J $O -M AndroidManifest.xml -S res -I $RES
javac -nowarn --release 8 -encoding UTF-8 -cp "$1" -d $O/c $(find src $O -name "*.java") 2>&1 | grep -v "^Note\|JAVA_TOOL\|warning" || true
java -cp "$2" com.android.dx.command.Main --dex --min-sdk-version=26 --output=$O/classes.dex $O/c 2>&1 | grep -v JAVA_TOOL || true
aapt package -f -M AndroidManifest.xml -S res -I $RES -F $O/a.apk; (cd $O; aapt add a.apk classes.dex >/dev/null)
zipalign -f 4 $O/a.apk $O/b.apk
apksigner sign --ks "$3" --ks-pass "file:$4" --min-sdk-version 26 --out ../../static/evim-baslatici.apk $O/b.apk
apksigner verify --print-certs ../../static/evim-baslatici.apk | head -1; rm -f ../../static/*.idsig; ls -la ../../static/evim-baslatici.apk; rm -rf $O
