title: ffmpeg
lead: 動画と音声のファイルから、長さ・解像度・コーデックなどの情報を記録できます。1 つずつ再生しなくても、情報を見て確かめたり、条件に合うファイルを探したりできます。
alias: ffprobe 動画の情報 音声の情報 長さ 再生時間 解像度 コーデック ビットレート フレームレート fps 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

ffmpeg をインストールすると、次のプラグインが加わります。

※ オンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [CollectorPlugin](kind-collector.md) | [ffmpeg](#collector-ffmpeg) |

## インストールするもの {#install data-alias="FFmpeg ffprobe gyan.dev ダウンロード ライセンス"}

インストールすると、動画・音声を扱うソフト FFmpeg の、次の 2 つのプログラムの最新版を取得します。

| 名前 | 種類 | 取得元 | 使いみち |
|---|---|---|---|
| ffprobe.exe | プログラム | [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) | 動画・音声の情報の読み取り |
| ffmpeg.exe | プログラム | [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) | FFmpeg の本体。ffprobe.exe と一緒に取得（Wafer は使いません） |

※ くわしくは「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## CollectorPlugin {#collector data-alias="収集 記録"}

### ffmpeg {#collector-ffmpeg data-default="オン" data-alias="Duration Width Height VideoCodec AudioCodec FrameRate Bitrate 縦横比"}

#### 概要 {#collector-ffmpeg-summary}

動画と音声のファイルの情報を、[バックグラウンドの収集](metadata.md)で記録できるようにします。記録した情報は、[MetaViewer Panel](panel-meta-viewer.md) の **ffmpeg** に表示されます。

![MetaViewer Panel の ffmpeg に、動画の長さ・解像度・コーデックなどが並んでいるところ](ext_ffmpeg)

#### 対応拡張子 {#collector-ffmpeg-files}

.mp4 .mkv .webm .avi .mov .wmv .flv .ts .m4v .mpg .mpeg .mp3 .flac .wav .ogg .m4a .aac .wma .opus

※ ZIP ファイルの中の動画・音声の情報は、記録されません。

#### 追加されるもの {#collector-ffmpeg-adds}

次の項目が記録されます。ファイルに無い情報は、項目そのものが記録されません。

| 項目 | 内容 |
|---|---|
| Duration | 長さ（秒。例：5.000000） |
| Bitrate | ファイル全体の 1 秒あたりのデータ量（ビット） |
| FormatName・FormatLongName | ファイル形式の短い名前・くわしい名前 |
| Tag/title など | 曲名など、ファイルにもともと書き込まれている情報 |
| VideoCodec・VideoCodecLong | 映像のコーデック（圧縮の方式）の短い名前（例：h264）・くわしい名前 |
| Width・Height | 映像の幅・高さ（ピクセル） |
| FrameRate | 1 秒あたりのコマの数（例：30.000） |
| PixelFormat | 映像の色の記録形式 |
| VideoBitrate | 映像の 1 秒あたりのデータ量（ビット） |
| VideoTag/language など | 言語など、映像にもともと書き込まれている情報 |
| AudioCodec・AudioCodecLong | 音声のコーデックの短い名前・くわしい名前 |
| SampleRate | 音声のサンプリング周波数（Hz） |
| Channels | 音声のチャンネルの数（ステレオは 2） |
| AudioBitrate | 音声の 1 秒あたりのデータ量（ビット） |
| AudioTag/language など | 言語など、音声にもともと書き込まれている情報 |

※ 映像や音声がいくつも入っているファイルでは、それぞれ最初の 1 つの情報が記録されます。カバー画像が付いた音声ファイルでは、Width・Height など映像の項目に、カバー画像の情報が記録されます。

※ スマートフォンなどで縦向きに撮影した動画では、Width（幅）と Height（高さ）が入れ替わって記録されることがあります。そのときも、[GridViewer Panel](panel-grid.md) には、見た目のとおり縦長のセルで並びます。

※ .ogg・.opus では、曲名などが Tag/title ではなく AudioTag/title に記録されます。

#### できること {#collector-ffmpeg-actions}

- [Search Panel](panel-search.md) で項目を選択して検索できます。たとえば **ffmpeg** の **VideoCodec** を選択して h264 と入力すると、コーデックが H.264 の動画に絞り込めます。くわしくは「[項目を選択して文字で検索する](search.md#text)」をご覧ください。
- [Batch Renamer Panel](panel-batch-renamer.md) で **Meta (Raw)** の列を加えると、記録した項目をファイル名に使えます。

※ 記録する項目は選択できます。くわしくは「[記録する項目を選ぶ](metadata.md#filter)」をご覧ください。

※ データベースごとに、収集に使うかを切り替えられます。情報が集まらないときは、[Plugin Manager Panel](panel-plugin-manager.md) の **Collectors** Tab で、使うデータベースの列にチェックが付いているかを確かめてください。くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。
