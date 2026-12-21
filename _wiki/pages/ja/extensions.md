title: 拡張機能のインストール
lead: 拡張機能をインストールすると、対応するファイル形式や機能を追加できます。

## 拡張機能をインストールする {#install data-alias="インストール 入れ方 導入 plugin manager プラグイン"}

[メニュー](menu.md)の [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) を選択すると、[Plugin Manager Panel](panel-plugin-manager.md) が表示されます。

1. インストールする拡張機能を探す

    ★ の付いた拡張機能は推奨です。

2. **Install** をクリックする

    ボタンが **Restart Required** に変わり、押せなくなります。インストールは次の再起動で行われます。

3. Plugin Manager Panel の **Restart** をクリックする

    再起動後にインストールが始まります。完了まで数分かかる場合があります。

![Plugin Manager Panel](plugin_manager)

## プラグインを有効にする {#manager data-alias="有効 無効 オン オフ 切り替え プラグイン Collector Parser 収集 Collectors Default for New Databases Per-Database Assignment Delete data Save Revert Restart"}

[Plugin Manager Panel](panel-plugin-manager.md) で、インストールした拡張機能のプラグインと、データベースごとに使う [CollectorPlugin](kind-collector.md)・[ParserPlugin](kind-parser.md) を有効にできます。

拡張機能のカードには、プラグインの行（1）が並びます。チェックを付けたプラグインが Wafer で使われます。**Collectors** Tab の **Default for New Databases**（2）は、新しく追加するデータベースで使う CollectorPlugin・ParserPlugin の初期設定です。**Per-Database Assignment**（3）では、データベースごとに使う CollectorPlugin・ParserPlugin を選択します。

**Save**（4）をクリックすると変更が保存され、再起動の確認の画面が表示されます。**Restart** をクリックすると Wafer が再起動し、変更が反映されます。

※ **Save** の前に **Revert** をクリックすると、変更が取り消されます。

※ 再起動の確認で **Not Now** をクリックしたときは、あとで Plugin Manager Panel の **Restart** をクリックすると反映されます。

※ **Per-Database Assignment** で CollectorPlugin・ParserPlugin のチェックを外して保存するときは、確認の画面が表示されます。**Delete data** をオンにすると収集した情報が消え、そのプラグインをもう一度有効にしたときに収集し直されます。**Delete data** がオフなら情報は残り、もう一度有効にするとそのまま使えます。

![Plugin Manager Panel のプラグインの行と Collectors Tab](plugin_settings)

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
