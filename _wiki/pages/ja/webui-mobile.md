title: ほかの機器からの表示
lead: スマートフォンなど、ほかの機器や外出先から WebUI につなぐ方法です。つなぎ方を決める WebUI Settings の画面も、このページで説明します。

## ほかの機器から表示できるようにする {#allow data-alias="スマホ スマートフォン タブレット 携帯 ネットワーク LAN Wi-Fi 接続 Host All interfaces ファイアウォール"}

1. [Wafer WebUI のウィンドウ](webui-start.md#window)の **Settings** をクリックする

    **WebUI Settings** の画面が表示されます。

2. **Host** のプルダウンで **All interfaces (0.0.0.0)** を選択する
3. **Save & Restart** をクリックする

    WebUI が再起動します。

    ※ 初めてのときは、Windows のファイアウォールの確認の画面が表示されます。**アクセスを許可する** をクリックします。

同じネットワークにつないだ機器から、WebUI を表示できるようになります。

! WebUI にはパスワードがありません。同じネットワークにつないだ人は、だれでもソースフォルダのファイルを見られます。

![Wafer WebUI のウィンドウの Settings で WebUI Settings の画面を表示し、Host で All interfaces (0.0.0.0) を選択して Save & Restart をクリックするところ](webui_allow)

## スマートフォンで開く {#open data-alias="スマホ スマートフォン タブレット 携帯 アドレス URL IP 入力 開き方"}

Wafer WebUI のウィンドウに表示される、ほかの機器から開くアドレス（例：`http://111.222.333.444:8787`）を、スマートフォンのブラウザに入力すると、WebUI の画面が表示されます。

※ アドレスは、ネットワークごとに 1 行ずつ、左にネットワークの名前（Wi-Fi など）が付いて並びます。ふだんは 1 行目だけが表示され、その右端の矢印をクリックすると、ほかの行も表示されます。スマートフォンと同じネットワークの行のアドレスを使います。

※ 操作のしかたについて、くわしくは「[ファイルの表示・検索](webui-browse.md#touch)」をご覧ください。

![スマートフォンのブラウザで WebUI の画面を表示したところ](webui_phone)

## 外出先から表示する {#away data-alias="外出先 外部 外 インターネット リモート VPN Tailscale ZeroTier ルーター アクセス"}

1. パソコンとスマートフォンを、同じ VPN につなぐ

    ※ 手軽なのは、パソコンとスマートフォンにアプリを入れて同じアカウントでログインする [Tailscale](https://tailscale.com/) です。ほかに ZeroTier や、VPN サーバーの機能があるルーターも使えます。

2. 上の「ほかの機器から表示できるようにする」の手順で、**Host** を **All interfaces (0.0.0.0)** にする
3. スマートフォンのブラウザに、Wafer WebUI のウィンドウの、その VPN の行のアドレスを入力する

    ※ その行が表示されていないときは、1 行目の右端の矢印をクリックします。ルーターの VPN につないだときは、家のネットワーク（Wi-Fi など）の行のアドレスを使います。

家の外でも、スマートフォンで WebUI を表示できます。

※ Tailscale では、パソコンに付いた名前のアドレス（例：`http://my-pc.tail-example.ts.net:8787`）でも開けます。名前は Tailscale の管理画面で確かめられます。ほかの VPN の名前で開くときは、その名前を **Allowed hosts** に加えます。

! ルーターのポート開放や、インターネットへ公開するサービス（Tailscale Funnel・Cloudflare Tunnel・ngrok など）で、WebUI を公開しないでください。だれでもソースフォルダのファイルを見られます。

## WebUI Settings で変更する {#settings .stack data-alias="設定 Host Port ポート Allowed hosts 許可 ホスト Thumbnail cache サムネイル キャッシュ Save Restart WebUI"}

Wafer WebUI のウィンドウの **Settings** をクリックすると、**WebUI Settings** の画面が表示されます。

| 項目 | 変わること | 初期設定 |
|---|---|---|
| **Host** | どこから表示できるか。**Local only (127.0.0.1)** はこのパソコンだけ、**All interfaces (0.0.0.0)** は同じネットワークの機器からも | Local only (127.0.0.1) |
| **Port** | アドレスの最後の数（1〜65535） | 8787 |
| **Allowed hosts** | ブラウザのアドレスに使える名前。IP アドレスの代わりに名前（例：`photos.example.com`、`*.example.com`）で開くときに、＋ で加える（－ で消す）。灰色の行は、加えなくても使えるもの | なし（灰色の行だけ） |
| **Thumbnail cache on disk** | パソコンに保存しておくサムネイルの量の上限 | 512 MiB |

![WebUI Settings の画面](webui_settings)

※ **Save** は保存だけで、変更は WebUI を再起動すると反映されます。**Save & Restart** は、保存して WebUI を再起動します。

※ WebUI だけを再起動するときは、Wafer WebUI のウィンドウの **Menu** から [**Process › Restart WebUI**](commands-process.md#webui.restart) を選択します。

※ **Host** が **All interfaces (0.0.0.0)** のときは、灰色の行が IP アドレスや Tailscale の名前（`*.ts.net`）などに変わり、**Allowed hosts** に加えなくても開けます。
