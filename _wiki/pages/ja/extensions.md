title: 拡張機能のインストール
lead: 拡張機能をインストールすると、対応するファイル形式や機能を追加できます。

## 拡張機能をインストールする {#install data-alias="インストール 入れ方 導入 plugin manager プラグイン"}

1. [メニュー](menu.md)の [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) を選択する

    [Plugin Manager Panel](panel-plugin-manager.md) が表示されます。

2. インストールする拡張機能を探す

    ※ ★ の付いた拡張機能（1）は推奨です。

3. 拡張機能の **Install**（2）をクリックする

    ボタンが **Restart Required** に変わります。

4. Plugin Manager Panel の **Restart**（3）をクリックする

Wafer が再起動し、インストールが始まります。

※ 完了まで数分かかる場合があります。

※ 情報を集める拡張機能（[exiftool](extension-exiftool.md)・[ffmpeg](extension-ffmpeg.md)・[zip](extension-zip.md) など）をインストールしても情報が増えないときは、使うデータベースで、そのプラグインにチェックを付けます。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

![Plugin Manager Panel。1 は推奨の拡張機能、2 は Install、3 は Restart](plugin_manager)

## プラグインを有効にする {#manager data-alias="有効 無効 オン オフ 切り替え プラグイン Save Revert Restart Not Now"}

1. [メニュー](menu.md)の [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) を選択する

    [Plugin Manager Panel](panel-plugin-manager.md) が表示されます。

2. 拡張機能のカードで、プラグインの行のチェックを付け外しする

    ※ 拡張機能には、機能ごとのプラグインが入っています。チェックを外したプラグインは使われません。

3. **Save** をクリックする

    **Restart Required** の画面が表示されます。

4. **Restart Required** の画面の **Restart** をクリックする

    ※ **Not Now** をクリックしたときは、あとで Plugin Manager Panel の **Restart** をクリックすると反映されます。

Wafer が再起動し、チェックを付けたプラグインが使われます。

※ **Save** の前に **Revert** をクリックすると、変更が取り消されます。

※ Plugin Manager Panel の **Collectors** Tab では、データベースごとに収集に使うプラグインを選択できます。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

![Plugin Manager Panel でプラグインにチェックを付け、Save と Restart をクリックすると、Wafer が再起動するところ](plugin_settings)

## 推奨の拡張機能 {#recommended .cards data-alias="必須 推奨 おすすめ まず入れる プラグイン image video animated"}

はじめに次の 3 つのインストールを推奨します。

<ul>
<li><a href="extension-image.md"><span class="star">★ 推奨</span><b>画像の表示</b><span>image</span><span>JPEG・PNG・BMP・静止画の GIF・WebP</span></a></li>
<li><a href="extension-video.md"><span class="star">★ 推奨</span><b>動画の再生</b><span>video</span><span>MP4・MKV・WebM・AVI・MOV など</span></a></li>
<li><a href="extension-animated.md"><span class="star">★ 推奨</span><b>アニメーション画像の再生</b><span>animated</span><span>動く GIF・WebP、拡張子が .apng の APNG</span></a></li>
</ul>

## その他の拡張機能 {#more data-alias="目的 追加 拡張 一覧"}

用途に合わせてインストールしてください。

※ **Install** の代わりに **No Dependencies** と表示される拡張機能は、インストールしなくても使えます。

| 拡張機能 | 追加される機能 |
|---|---|
| [zip](extension-zip.md) | ZIP ファイルの中身の表示 |
| [exiftool](extension-exiftool.md) | 写真の撮影日時、カメラ設定などの収集 |
| [ffmpeg](extension-ffmpeg.md) | 動画・音声の長さ、解像度などの収集 |
| [text_generation](extension-text_generation.md) | AI 生成画像のプロンプト、生成設定の収集 |
| [wd14](extension-wd14.md) | AI による画像のタグ付け |
| [florence](extension-florence.md) | AI による画像の説明文の作成 |
| [color](extension-color.md) | 色による絞り込み |
| [duplicate](extension-duplicate.md) | 重複ファイルの検出 |
| [mapping](extension-mapping.md) | 似ているファイルをまとめたマップ表示 |
| [additional_filters](extension-additional_filters.md) | 日付や正規表現による絞り込み |
| [additional_layout](extension-additional_layout.md) | [GridViewer Panel](panel-grid.md) のレイアウトの追加 |
