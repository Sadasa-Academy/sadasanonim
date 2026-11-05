"""Layar-layar aplikasi."""


def build_pages(win):
    from .alat import JaringanPage, NerPage
    from .berkas import BerkasPage
    from .laporan import LaporanPage
    from .profil import ProfilPage
    from .pulihkan import PulihkanPage
    from .simpan import SimpanPage
    from .tinjau import TinjauPage
    return [cls(win) for cls in (BerkasPage, ProfilPage, TinjauPage, SimpanPage, LaporanPage, PulihkanPage, NerPage,
                                 JaringanPage)]
