# FajarLoopStudio V2.6 User Friendly Ultra Light
Windows: ekstrak ZIP, jalankan build_exe.bat (Python dan internet diperlukan untuk PyInstaller). Buka dist/FajarLoopStudio.exe; ffmpeg.exe disalin otomatis. Jangan gunakan EXE V2.4.

Smart Copy + Original + fade 0 mempertahankan stream video; MP3 kompatibel dapat disalin langsung. Mode A memilih banyak video dengan playlist sama, Mode B menyimpan konfigurasi masing-masing. Nama output mengikuti nama video, Rename opsional. Gunakan folder output berbeda dari sumber.

V2.5: batch lanjut setelah error; Retry gagal untuk pekerjaan gagal, Start Queue untuk pending/cancelled. Antrean dan status disimpan di LOCALAPPDATA/FajarLoopStudio/queue.json. Cache MP3 satu playlist terakhir per batch, berdasarkan urutan, ukuran dan waktu modifikasi sumber; dibersihkan saat batch berakhir normal. Peringatan ruang <1 GB, gagal awal jika <100 MB; bukan estimasi ukuran output. Log ringkas dan ringkasan waktu batch. Penutupan normal menunggu pembatalan worker. File sementara dapat tersisa jika proses dimatikan paksa.

Batas: timecode masih perkiraan, X-Fade maksimal 150 segmen, drag & drop belum tersedia. EXE dan Quick Sync perlu diuji di Windows. Tidak menggunakan ffprobe. Kompresi tetap aplikasi terpisah.

## V2.6 User Friendly
Logo loop/play pada header dan ikon EXE. Arahkan kursor atau fokuskan kontrol untuk melihat panduan pada baris bawah. Konfirmasi sebelum membatalkan render atau menghapus antrean. Tombol Buka Folder Output membuka lokasi output yang dipilih. Status penambahan batch muncul tanpa dialog berulang. Notifikasi hasil/error tetap menggunakan dialog Windows. Mesin render V2.5 tidak diubah.

## GitHub
Upload isi ZIP (termasuk .github dan .gitignore) ke root repository. Actions > Build Windows EXE > Run workflow. Unduh artifact setelah sukses. Artifact hanya berisi EXE aplikasi; gunakan ffmpeg.exe dari paket portable V2.6 di folder yang sama. FFmpeg tidak disimpan di Git karena ukurannya melebihi 100 MiB. Untuk distribusi publik FFmpeg, verifikasi lisensi build dan kewajiban distribusi sumber sebelum mengunggah binary. Tidak ada lisensi proyek yang ditetapkan otomatis.
