title: video
lead: GridViewer Panel と FileViewer Panel で動画を再生できます。GridViewer Panel ではセルに並べたまま何本も同時に再生できるので、動画を見比べながら探せます。
alias: 動画 再生 mpv ムービー おすすめ 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

video をインストールすると、次の 4 つのプラグインが加わります。

※ それぞれのオンとオフは、[Plugin Manager Panel](panel-plugin-manager.md) で切り替えられます。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [GridPlugin](kind-grid.md) | [video](#grid-video) |
| [ViewerPlugin](kind-viewer.md) | [video](#viewer-video) |
| [CommandPlugin](kind-command.md) | [Widgets › Video (Grid)](#command-widgets-video-grid)<br>[Widgets › Video (Viewer)](#command-widgets-video-viewer) |

## インストールするもの {#install data-alias="mpv libmpv python-mpv ダウンロード ライセンス"}

インストールすると、次の 2 つを取得します。libmpv-2.dll は、そのときの最新版を取得します。

| 名前 | 種類 | 取得元 | 使いみち |
|---|---|---|---|
| python-mpv 1.0.8 | Python のパッケージ | [PyPI](https://pypi.org/project/python-mpv/) | 動画を再生するプログラム mpv の Wafer からの操作 |
| libmpv-2.dll | ライブラリ | GitHub の [mpv-winbuild-cmake](https://github.com/shinchiro/mpv-winbuild-cmake) | 動画の再生 |

※ くわしくは「[拡張機能のインストール](extensions.md#install)」をご覧ください。

## GridPlugin {#grid data-alias="グリッド セル プレビュー"}

### video {#grid-video data-default="オン" data-alias="GridViewer セル"}

#### 概要 {#grid-video-summary}

[GridViewer Panel](panel-grid.md) のセルの中で、動画を再生できるようにします。動画のセルには Windows のサムネイルを表示し、カーソルを合わせるか選択すると、そのセルの中で再生が始まります。Ctrl + クリックでいくつも選択すると、選択した動画は再生を続けるので、並べて同時に見比べられます。

![GridViewer Panel で、動画のセルを順に選択し、同時に再生しているところ](ext_video_grid)

#### 対応拡張子 {#grid-video-files}

.mp4 .mkv .webm .avi .mov .wmv .flv .m4v .ts .mpg .mpeg

※ ZIP ファイルの中の動画は、[zip](extension-zip.md) もインストールすると再生できます。

#### できること {#grid-video-actions}

- カーソルを合わせた動画を再生し、外すと止めます。メニューの [**Widgets › Video › Autoplay on Hover**](commands-widgets-video.md#vgrid.toggle_hover_autoplay) をオフにすると、カーソルを合わせても再生しません。
- 選択した動画は、選択を解除するまで再生を続けます。メニューの [**Widgets › Video › Autoplay on Select**](commands-widgets-video.md#vgrid.toggle_select_autoplay) をオフにすると、選択しても再生しません。同時に再生するのは初期設定で 3 つまでで、4 つ目を選択すると最初に選択した動画が止まります。数はメニューの [**Widgets › Video › Max Playback Slots**](commands-widgets-video.md#vgrid.set_max_playback_slots) のオプションで変更できます。
- メニューの [**Widgets › Video › Autoplay on Appear**](commands-widgets-video.md#vgrid.toggle_appear_autoplay) をオンにすると、画面に表示された動画を、同時に再生する数まで自動で再生します。初期設定ではオフです。数は選択した動画とは別に数え、メニューの [**Widgets › Video › Max Playback Slots**](commands-widgets-video.md#vgrid.set_max_playback_slots) で変更できます。
- メニューの [**Widgets › Video › Pause in Background**](commands-widgets-video.md#vgrid.toggle_pause_in_background) をオンにすると、Wafer 以外のアプリを操作している間は一時停止し、Wafer に戻ると再開します。初期設定ではオフです。
- 音も再生します。音量はメニューの [**Widgets › Video › Preview Volume Up**](commands-widgets-video.md#vgrid.volume_up)・[**Preview Volume Down**](commands-widgets-video.md#vgrid.volume_down) で変更でき、[FileViewer Panel](panel-content-viewer.md) の動画とは別です。
- 自動で再生する条件・音量・同時に再生する数は、次に起動したときも残ります。

※ 条件と数を変更するメニューの項目について、くわしくは「[Widgets › Video (Grid) Plugin](#command-widgets-video-grid)」をご覧ください。

## ViewerPlugin {#viewer data-alias="ビューア 再生"}

### video {#viewer-video data-default="オン" data-alias="操作バー FileViewer"}

#### 概要 {#viewer-video-summary}

[FileViewer Panel](panel-content-viewer.md) で、動画を再生できるようにします。動画を開くと先頭から再生が始まり、動画の上でマウスを動かすと、下に再生／一時停止・シークバー・時間・音量の操作バーを表示します。

![FileViewer Panel で動画を再生し、マウスを動かして操作バーを表示しているところ](ext_video_viewer)

#### 対応拡張子 {#viewer-video-files}

.mp4 .mkv .webm .avi .mov .wmv .flv .m4v .ts .mpg .mpeg

※ ZIP ファイルの中の動画は、[zip](extension-zip.md) もインストールすると再生できます。

#### できること {#viewer-video-actions}

- ホイールで音量を変更できます。ホイールには [Volume Up Command](commands-widgets-video.md#vview.volume_up)・[Volume Down Command](commands-widgets-video.md#vview.volume_down) が割り当てられています。音量は [GridViewer Panel](panel-grid.md) の動画とは別です。
- ホイールクリックで、再生／一時停止を切り替えられます。ホイールクリックには [Play/Pause Command](commands-widgets-video.md#vview.toggle_pause) が割り当てられています。
- 右ボタンを押したままクリックすると、動画をパネルに収めるか、パネルいっぱいに広げるかを切り替えられます。右ボタンを押したままのクリックには [Contain/Cover Command](commands-widgets-video.md#vview.toggle_fit_mode) が割り当てられています。
- 操作バーは、マウスを 3 秒動かさないと消えます。
- シーク・コマ送り・消音・再生速度は、[Widgets › Video (Viewer) Plugin](#command-widgets-video-viewer) のコマンドで操作できます。
- 初期設定では繰り返し再生します。メニューの [**Widgets › Video › Loop**](commands-widgets-video.md#vview.toggle_loop) をオフにすると、最後のコマで止まります。
- メニューの [**Widgets › Video › Pause in Background**](commands-widgets-video.md#vview.toggle_pause_in_background) をオンにすると、Wafer 以外のアプリを操作している間は一時停止し、Wafer に戻ると再開します。初期設定ではオフです。

※ マウスの操作は変更できます。くわしくは「[操作の割り当て](bindings.md)」をご覧ください。

## CommandPlugin {#command data-alias="コマンド メニュー"}

### Widgets › Video (Grid) {#command-widgets-video-grid data-default="オン" data-alias="Widgets/Video Autoplay"}

#### 概要 {#command-widgets-video-grid-summary}

[GridViewer Panel](panel-grid.md) の動画の音量・自動で再生する条件・同時に再生する数を、メニューから変更できるようにします。項目は Video Grid と Autoplay のラベルの下と、その下の区切りのあとに並び、GridViewer Panel の動画にだけ効きます。

![Widgets › Video のメニューの、Video Grid と Autoplay の部分](ext_video_menu_grid)

#### 追加されるもの {#command-widgets-video-grid-adds}

[メニュー](menu.md)の [**Widgets › Video**](commands-widgets-video.md) から、次の 7 つの項目を選択できます。

| ラベル | 項目 |
|---|---|
| Video Grid | [Preview Volume Up](commands-widgets-video.md#vgrid.volume_up)<br>[Preview Volume Down](commands-widgets-video.md#vgrid.volume_down)<br>[Max Playback Slots](commands-widgets-video.md#vgrid.set_max_playback_slots) |
| Autoplay | [Autoplay on Select](commands-widgets-video.md#vgrid.toggle_select_autoplay)<br>[Autoplay on Hover](commands-widgets-video.md#vgrid.toggle_hover_autoplay)<br>[Autoplay on Appear](commands-widgets-video.md#vgrid.toggle_appear_autoplay) |
| （ラベルなし） | [Pause in Background](commands-widgets-video.md#vgrid.toggle_pause_in_background) |

#### できること {#command-widgets-video-grid-actions}

- [Preview Volume Up](commands-widgets-video.md#vgrid.volume_up)・[Preview Volume Down](commands-widgets-video.md#vgrid.volume_down) で、音量を 5 ずつ上げ下げできます。
- [Max Playback Slots](commands-widgets-video.md#vgrid.set_max_playback_slots) で、同時に再生する数を 1〜50 に変更できます。選択した動画と、画面に表示された動画のそれぞれに効きます。
- [Autoplay on Select](commands-widgets-video.md#vgrid.toggle_select_autoplay)・[Autoplay on Hover](commands-widgets-video.md#vgrid.toggle_hover_autoplay)・[Autoplay on Appear](commands-widgets-video.md#vgrid.toggle_appear_autoplay) で、選択した動画・カーソルを合わせた動画・画面に表示された動画を、それぞれ自動で再生するか切り替えられます。初期設定では、画面に表示された動画だけがオフです。
- [Pause in Background](commands-widgets-video.md#vgrid.toggle_pause_in_background) で、Wafer 以外のアプリを操作している間、一時停止するか切り替えられます。初期設定ではオフです。

※ くわしくは「[Widgets › Video Commands](commands-widgets-video.md)」をご覧ください。

### Widgets › Video (Viewer) {#command-widgets-video-viewer data-default="オン" data-alias="Widgets/Video シーク コマ送り"}

#### 概要 {#command-widgets-video-viewer-summary}

[FileViewer Panel](panel-content-viewer.md) の動画を、メニューから操作できるようにします。項目は Video Viewer のラベルの下に並び、FileViewer Panel の動画にだけ効きます。

![Widgets › Video のメニューの、Video Viewer の部分](ext_video_menu_viewer)

#### 追加されるもの {#command-widgets-video-viewer-adds}

[メニュー](menu.md)の [**Widgets › Video**](commands-widgets-video.md) から、次の 14 の項目を選択できます。

| ラベル | 項目 |
|---|---|
| Video Viewer | [Play/Pause](commands-widgets-video.md#vview.toggle_pause)<br>[Seek Forward](commands-widgets-video.md#vview.seek_forward)<br>[Seek Backward](commands-widgets-video.md#vview.seek_backward)<br>[Next Frame](commands-widgets-video.md#vview.frame_step)<br>[Previous Frame](commands-widgets-video.md#vview.frame_back_step)<br>[Volume Up](commands-widgets-video.md#vview.volume_up)<br>[Volume Down](commands-widgets-video.md#vview.volume_down)<br>[Mute](commands-widgets-video.md#vview.toggle_mute)<br>[Contain/Cover](commands-widgets-video.md#vview.toggle_fit_mode)<br>[Speed Up](commands-widgets-video.md#vview.speed_up)<br>[Speed Down](commands-widgets-video.md#vview.speed_down)<br>[Set Speed](commands-widgets-video.md#vview.set_speed)<br>[Loop](commands-widgets-video.md#vview.toggle_loop)<br>[Pause in Background](commands-widgets-video.md#vview.toggle_pause_in_background) |

#### できること {#command-widgets-video-viewer-actions}

- [Seek Forward](commands-widgets-video.md#vview.seek_forward)・[Seek Backward](commands-widgets-video.md#vview.seek_backward) で、10 秒ずつ先や前へ移動できます。
- [Next Frame](commands-widgets-video.md#vview.frame_step)・[Previous Frame](commands-widgets-video.md#vview.frame_back_step) で、1 コマずつ先や前へ送れます。
- [Volume Up](commands-widgets-video.md#vview.volume_up)・[Volume Down](commands-widgets-video.md#vview.volume_down)・[Mute](commands-widgets-video.md#vview.toggle_mute) で、音量を 5 ずつ上げ下げし、消音を切り替えられます。
- [Speed Up](commands-widgets-video.md#vview.speed_up)・[Speed Down](commands-widgets-video.md#vview.speed_down)・[Set Speed](commands-widgets-video.md#vview.set_speed) で、再生速度を 0.25 倍ずつ変更するか、倍率を指定できます。
- [Contain/Cover](commands-widgets-video.md#vview.toggle_fit_mode) で、動画をパネルに収めるか、パネルいっぱいに広げるかを切り替えられます。
- [Loop](commands-widgets-video.md#vview.toggle_loop) で、繰り返し再生するか切り替えられます。初期設定ではオンです。
- [Pause in Background](commands-widgets-video.md#vview.toggle_pause_in_background) で、Wafer 以外のアプリを操作している間、一時停止するか切り替えられます。初期設定ではオフです。

※ くわしくは「[Widgets › Video Commands](commands-widgets-video.md)」をご覧ください。
