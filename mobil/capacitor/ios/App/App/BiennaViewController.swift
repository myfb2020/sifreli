import UIKit
import WebKit
import Capacitor

/// Capacitor'un ana ekranı. Tek farkı: "İnternet bağlantısı yok" sayfası yalnız gerçek
/// bağlantı hatalarında açılır. Capacitor bunu her yarıda kalan sayfada açıyordu
/// (yüklenirken başka yere dokunmak, indirme bağlantısı, çift dokunuş…).
class BiennaViewController: CAPBridgeViewController {
    private var vekil: GezinmeVekili?

    override func capacitorDidLoad() {
        super.capacitorDidLoad()
        guard let web = webView, let asil = web.navigationDelegate else { return }
        let v = GezinmeVekili(asil: asil, hataSayfasi: bridge?.config.errorPathURL)
        vekil = v                       // navigationDelegate zayıf tutulur; vekili burada saklıyoruz
        web.navigationDelegate = v
    }
}

/// Capacitor'un gezinme yöneticisinin önüne konan ince katman: hata dışındaki her şeyi aynen ona iletir.
final class GezinmeVekili: NSObject, WKNavigationDelegate {
    private weak var asil: WKNavigationDelegate?
    private let hataSayfasi: URL?
    private static let site = "uretim.biennafur.com"

    init(asil: WKNavigationDelegate, hataSayfasi: URL?) {
        self.asil = asil
        self.hataSayfasi = hataSayfasi
    }

    // Bu sınıfın yazmadığı bütün yöntemler Capacitor'un kendi yöneticisine gider.
    override func responds(to aSelector: Selector!) -> Bool {
        super.responds(to: aSelector) || (asil?.responds(to: aSelector) ?? false)
    }

    override func forwardingTarget(for aSelector: Selector!) -> Any? {
        (asil?.responds(to: aSelector) ?? false) ? asil : nil
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        hata(webView, error) { asil?.webView?(webView, didFailProvisionalNavigation: navigation, withError: error) }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        hata(webView, error) { asil?.webView?(webView, didFail: navigation, withError: error) }
    }

    private func hata(_ webView: WKWebView, _ error: Error, _ ilet: () -> Void) {
        let e = error as NSError
        guard GezinmeVekili.baglantiHatasi(e) else {
            // İptal, yarıda kalan yükleme, indirme vb.: sayfa olduğu gibi kalır.
            NSLog("Bienna: gezinme yarıda kaldı (%@ %d), çevrimdışı sayfası açılmadı", e.domain, e.code)
            return
        }
        guard let hataSayfasi = hataSayfasi else { ilet(); return }
        var adres = URLComponents(url: hataSayfasi, resolvingAgainstBaseURL: false)
        let geri = (e.userInfo[NSURLErrorFailingURLErrorKey] as? URL) ?? webView.url
        if let geri = geri, geri.host == GezinmeVekili.site {
            adres?.queryItems = [URLQueryItem(name: "geri", value: geri.absoluteString)]
        }
        webView.load(URLRequest(url: adres?.url ?? hataSayfasi))
    }

    static func baglantiHatasi(_ e: NSError) -> Bool {
        guard e.domain == NSURLErrorDomain else { return false }
        return [NSURLErrorNotConnectedToInternet, NSURLErrorTimedOut, NSURLErrorCannotFindHost,
                NSURLErrorCannotConnectToHost, NSURLErrorNetworkConnectionLost, NSURLErrorDNSLookupFailed,
                NSURLErrorDataNotAllowed, NSURLErrorInternationalRoamingOff, NSURLErrorCallIsActive,
                NSURLErrorSecureConnectionFailed].contains(e.code)
    }
}
