#!/data/data/com.termux/files/usr/bin/bash
# Evim'i Android tablete (Termux) kurar ya da yeniden kurar.
# Tek satirla calistir:
#   curl -sL https://raw.githubusercontent.com/mertkusku39-lab/evim/main/tablet-kurulum.sh | bash
set -e
DEPO="https://github.com/mertkusku39-lab/evim"

echo ">>> Paketler kuruluyor (birkac dakika surebilir)..."
pkg update -y -o Dpkg::Options::="--force-confold"
pkg install -y -o Dpkg::Options::="--force-confold" python git
pip install -q flask requests

echo ">>> Evim indiriliyor..."
if [ -d ~/evim/.git ]; then
  git -C ~/evim pull --ff-only
else
  rm -rf ~/evim-yeni
  git clone "$DEPO" ~/evim-yeni
  # Eski kurulumdaki ayarlari (Tuya anahtarlari, PIN) koru
  if [ -f ~/evim/config.json ]; then cp ~/evim/config.json ~/evim-yeni/; fi
  rm -rf ~/evim
  mv ~/evim-yeni ~/evim
fi

echo ">>> Otomatik baslatma ayarlaniyor..."
mkdir -p ~/.termux/boot
cat > ~/.termux/boot/evim.sh <<'BOOT'
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock
export EVIM_LOOP=1
cd ~/evim
while true; do python app.py >> ~/evim.log 2>&1; sleep 3; done
BOOT
chmod +x ~/.termux/boot/evim.sh

cat > ~/evim-baslat.sh <<'RUN'
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock
pkill -f "python app.py" 2>/dev/null || true
export EVIM_LOOP=1
cd ~/evim
# Evim kapanirsa 3 saniye sonra kendiliginden yeniden baslar (durdurmak icin CTRL+C iki kez)
while true; do python app.py; echo "Evim durdu, yeniden baslatiliyor..."; sleep 3; done
RUN
chmod +x ~/evim-baslat.sh

echo ""
echo "=== Kurulum bitti ==="
echo "Evim'i baslatmak icin:  ~/evim-baslat.sh"
echo "Tablette ac: http://localhost:5000"
