title: additional_layout
lead: GridViewer Panel のレイアウトを 6 つ増やします。大きいサムネイルと小さいサムネイルを組み合わせた画面にできるので、写真集のようにファイルを眺めたいときに役立ちます。
alias: レイアウト 並べ方 配置 Bento MultiSpan Spiral Partition Justified タイル らせん 使いどころ

## 含まれているプラグイン {#plugins data-alias="プラグイン 種類 一覧"}

additional_layout には、次の 6 つのプラグインが含まれています。拡張機能をインストールしなくても使えます。

※ Justified (Optimized) Plugin と Partition (Aspect) Plugin は、初期設定ではオフです。使うときは、[Plugin Manager Panel](panel-plugin-manager.md) でオンにします。くわしくは「[プラグインを有効にする](extensions.md#manager)」をご覧ください。

| 種類 | 名前 |
|---|---|
| [LayoutPlugin](kind-layout.md) | [Bento](#layout-bento)<br>[MultiSpan Grid](#layout-multi-span)<br>[MultiSpan Tiling](#layout-multi-span-tiling)<br>[Justified (Optimized)](#layout-optimized-justified)<br>[Partition (Aspect)](#layout-ratio-partition)<br>[Spiral](#layout-spiral) |

## LayoutPlugin {#layout data-alias="レイアウト 並べ方 配置"}

### Bento {#layout-bento data-default="オン" data-alias="大小 枠 弁当 ベントー"}

#### 概要 {#layout-bento-summary}

[GridViewer Panel](panel-grid.md) に、大小の枠を組み合わせたレイアウトを加えます。1 つの枠に、続く 3 つのファイルを組み合わせて並べます。

![Bento のレイアウト](layout_bento)

#### 追加されるもの {#layout-bento-adds}

[メニュー](menu.md)の **Widgets › GridViewer › Layout** に [Bento](commands-widgets-gridviewer.md#grid.layout_bento) が加わります。

#### できること {#layout-bento-actions}

- 枠の大きさは、場所によって変わります。大きいサムネイルと小さいサムネイルが混ざり、画面に変化が付きます。
- サムネイルは、並べる場所の形に合わせて、端が切れて表示されることがあります。

### MultiSpan Grid {#layout-multi-span data-default="オン" data-alias="マス 3×3 正方形"}

#### 概要 {#layout-multi-span-summary}

[GridViewer Panel](panel-grid.md) に、正方形のマスを敷き詰めたレイアウトを加えます。1 つのファイルを、縦横比と空いている場所に合わせて、1×1 から最大 3×3 のマスを使って表示します。

![MultiSpan Grid のレイアウト](layout_multiSpan)

#### 追加されるもの {#layout-multi-span-adds}

[メニュー](menu.md)の **Widgets › GridViewer › Layout** に [MultiSpan Grid](commands-widgets-gridviewer.md#grid.layout_multiSpan) が加わります。

#### できること {#layout-multi-span-actions}

- マスを、正方形・横長・縦長に組み合わせて使います。横に長いファイルが、正方形に表示されることもあります。
- サムネイルは、並べる場所の形に合わせて、端が切れて表示されることがあります。

### MultiSpan Tiling {#layout-multi-span-tiling data-default="オン" data-alias="タイル マス 1×2 2×1 正方形"}

#### 概要 {#layout-multi-span-tiling-summary}

[GridViewer Panel](panel-grid.md) に、正方形と、正方形を横か縦に 2 つつないだ形を組み合わせたレイアウトを加えます。

![MultiSpan Tiling のレイアウト](layout_multiSpanTiling)

#### 追加されるもの {#layout-multi-span-tiling-adds}

[メニュー](menu.md)の **Widgets › GridViewer › Layout** に [MultiSpan Tiling](commands-widgets-gridviewer.md#grid.layout_multiSpanTiling) が加わります。

#### できること {#layout-multi-span-tiling-actions}

- 使う形が 3 種類だけなので、MultiSpan Grid よりサムネイルのサイズがそろいます。
- サムネイルは、並べる場所の形に合わせて、端が切れて表示されることがあります。

### Justified (Optimized) {#layout-optimized-justified data-default="オフ" data-alias="行の高さ そろえる 最適化"}

#### 概要 {#layout-optimized-justified-summary}

[GridViewer Panel](panel-grid.md) に、はじめから使える Justified より、行の高さがそろうレイアウトを加えます。Justified は上の行から順に決めますが、このレイアウトは、どの行もサムネイルサイズに近い高さになるように、次の行に移る所を決めます。

![Justified (Optimized) のレイアウト](layout_optimizedJustified)

#### 追加されるもの {#layout-optimized-justified-adds}

[Plugin Manager Panel](panel-plugin-manager.md) でオンにすると、[メニュー](menu.md)の [**Widgets › GridViewer › Layout**](commands-widgets-gridviewer.md#layout) に **Justified (Optimized)** が加わります。

#### できること {#layout-optimized-justified-actions}

- Justified と同じく、サムネイルは切れずに、元の縦横比のまま表示されます。
- 最後の行は幅いっぱいに広げないので、残りのファイルが少なくても、その行だけが大きくなることがありません。

### Partition (Aspect) {#layout-ratio-partition data-default="オフ" data-alias="分割 縦横比 隙間なく"}

#### 概要 {#layout-ratio-partition-summary}

[GridViewer Panel](panel-grid.md) に、画面を 2 つに分けることをくり返して、ファイルを並べるレイアウトを加えます。ファイルの縦横比に合わせて分けるので、縦長と横長のファイルが隙間なく組み合わさります。

![Partition (Aspect) のレイアウト。サイズの違う縦長と横長のサムネイルが隙間なく並ぶ](layout_ratioPartition)

#### 追加されるもの {#layout-ratio-partition-adds}

[Plugin Manager Panel](panel-plugin-manager.md) でオンにすると、[メニュー](menu.md)の [**Widgets › GridViewer › Layout**](commands-widgets-gridviewer.md#layout) に **Partition (Aspect)** が加わります。

#### できること {#layout-ratio-partition-actions}

- サムネイルは、並べる場所の形に合わせて、端が切れて表示されることがあります。
- 形の合う場所に並べるため、近くのファイルどうしで順番が入れ替わります。

### Spiral {#layout-spiral data-default="オン" data-alias="らせん 渦巻き 黄金比"}

#### 概要 {#layout-spiral-summary}

[GridViewer Panel](panel-grid.md) に、黄金比のらせんの形に並べるレイアウトを加えます。1 つ目のファイルがいちばん大きく表示され、続くファイルほど内側へ小さく並びます。

![Spiral のレイアウト](layout_spiral)

#### 追加されるもの {#layout-spiral-adds}

[メニュー](menu.md)の **Widgets › GridViewer › Layout** に [Spiral](commands-widgets-gridviewer.md#grid.layout_spiral) が加わります。

#### できること {#layout-spiral-actions}

- 1 つのらせんに入りきらないファイルは、続けて並ぶ次のらせんに入ります。次のらせんは、向きが反対になります。
- [サムネイルサイズ](panel-grid.md#size)を小さくすると、1 つのらせんに並ぶファイルが増えます。
- サムネイルは、並べる場所の形に合わせて、端が切れて表示されることがあります。
