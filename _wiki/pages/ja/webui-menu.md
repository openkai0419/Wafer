title: WebUI のメニュー
lead: ブラウザの WebUI の画面の右上にある ☰ のボタンのメニューです。Wafer WebUI のウィンドウの **Menu** とは別のものです。メニューで変えた設定は、ブラウザごとに保存されます。

## ファイルの一覧のメニュー {#list data-alias="設定 メニュー 一覧の表示 ☰ フォルダ 下の階層 ZIP レイアウト サムネイル サイズ 自動スクロール folder selection include contained files contained order layout thumbnail size auto scroll"}

ファイルの一覧の右上の ☰ のボタンをクリックすると、次の項目が並んだメニューが表示されます。

| 項目 | 変わること | 初期設定 |
|---|---|---|
| **folder selection** | フォルダをクリックしたとき、下の階層のファイルも並べるか（**all under the selected folder**）、そのフォルダのファイルだけか（**directly in the selected folder**） | all under the selected folder |
| **include contained files** | ZIP ファイルなどの中のファイルも一覧に並べる | オン |
| **contained order** | ZIP ファイルなどの中のファイルの並べ方。**separate** はほかのファイルと同じくソートの順に並べ、**grouped** はその ZIP ファイルなどのすぐ後ろに名前の順でまとめ、**grouped, reversed inside** はまとめた中を名前の逆の順にする | separate |
| **layout** | サムネイルのレイアウト。**justified** は行の高さをそろえ、**masonry** は列の幅をそろえる | justified |
| **thumbnail size (px)** | サムネイルのサイズ（128〜1024） | 256 |
| **auto scroll** | 一覧を自動でスクロールする | オフ |
| **auto scroll speed (px/s)** | 自動スクロールの速さ（5〜500） | 50 |

![ファイルの一覧の右上の ☰ のボタンで開いたメニュー](web_menu)

※ パソコンとスマートフォンでは、別々に設定します。同じブラウザでも、開くアドレスが違うと別々の設定になります。

※ ZIP ファイルの中のファイルを並べるには、拡張機能 [zip](extension-zip.md) が必要です。

※ ほかの機器からのつなぎ方は、Wafer WebUI のウィンドウの **WebUI Settings** で設定します（「[ほかの機器からの表示](webui-mobile.md#settings)」）。

## ファイルの表示中のメニュー {#viewer data-alias="表示中 メニュー ☰ フォルダ スライドショー 間隔 自動で隠す move to folder start slideshow slideshow interval auto hide UI"}

ファイルを表示しているときに右上の ☰ のボタンをクリックすると、次の項目が並んだメニューが表示されます。ファイルの一覧の右上の ☰ のボタンとは別のボタンです。

| 項目 | 動作 | 初期設定 |
|---|---|---|
| **move to folder** | 表示しているファイルのフォルダを、フォルダの一覧で選択する（表示を閉じる） | |
| **start slideshow** | スライドショーを始める（始めると **stop slideshow** に変わる） | |
| **slideshow interval (s)** | スライドショーの間隔（秒。0.5 以上） | 3 |
| **auto hide UI** | 画像に重なったボタンを、触らずに 3 秒たつと隠す | オン |

![ファイルの表示中に右上の ☰ のボタンで開いたメニュー](web_viewer_menu)
