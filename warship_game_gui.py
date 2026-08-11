# -*- coding: utf-8 -*-
"""
双人战争对战模拟游戏 —— 图形化界面（tkinter）
复用 warship_game.py 全部核心逻辑，提供可视化地图、双玩家面板、
运营/部署/双盲战法对话框、战斗日志展示。
运行：python warship_game_gui.py
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

# 复用核心逻辑
from warship_game import (
    Player, City, Corps, Warship, resolve_battle,
    economic_phase, gain_prestige, lose_prestige, commit_pending_prestige,
    TERRAIN_PLAIN, TERRAIN_MOUNTAIN, TERRAIN_RIVER,
    CITY_RIVER_MAIN, CITY_PLAIN_SMALL, CITY_FORTRESS, CITY_COEF,
    SHIP_LIGHT, SHIP_MEDIUM, SHIP_HEAVY, SHIP_COEF,
    TACTIC_ANNIHILATE, TACTIC_FLEE,
    RECRUIT_COST_FOOD, RECRUIT_COST_GOLD,
    MAX_CITY_LEVEL, UPGRADE_COST_GOLD, BRIDGE_COST_GOLD,
)

# 地形颜色
TERRAIN_COLOR = {
    TERRAIN_RIVER: "#4A90D9",
    TERRAIN_PLAIN: "#6BBE6B",
    TERRAIN_MOUNTAIN: "#B8860B",
}


def _build_terrain_grid():
    """生成 9×16 地形网格（参考HTML版：主河道列7/8、支流行6、南北山脉、森林点缀）"""
    t = [[TERRAIN_PLAIN for _ in range(16)] for _ in range(9)]
    for r in range(9):                      # 中央主河道（贯通南北）
        t[r][7] = TERRAIN_RIVER
        t[r][8] = TERRAIN_RIVER
    for cc in range(16):                    # 支流（贯穿东西）
        t[6][cc] = TERRAIN_RIVER
    mts = [[0, 2], [0, 3], [0, 4], [1, 3], [1, 2], [0, 13], [0, 12], [0, 11], [1, 12], [1, 13],
           [7, 2], [7, 3], [7, 4], [8, 3], [8, 2], [7, 13], [7, 12], [7, 11], [8, 12], [8, 13]]
    for r, cc in mts:                       # 南北山脉（镜像）
        t[r][cc] = TERRAIN_MOUNTAIN
    forests = [[1, 5], [2, 5], [3, 1], [4, 2], [4, 4], [5, 1], [7, 5], [8, 5],
               [1, 10], [2, 10], [3, 14], [4, 13], [4, 11], [5, 14], [7, 10], [8, 10], [3, 3], [3, 12]]
    for r, cc in forests:                   # 森林（视觉点缀，按平原计算）
        if t[r][cc] == TERRAIN_PLAIN:
            t[r][cc] = "forest"
    return t


TERRAIN_GRID_DATA = _build_terrain_grid()
# 格子配色（参考HTML版渐变色取主色/亮色两档）
CELL_COLORS = {
    TERRAIN_PLAIN: "#2C5227", "forest": "#1F421D",
    TERRAIN_RIVER: "#163A5C", TERRAIN_MOUNTAIN: "#453C30",
}
CELL_COLORS_HI = {
    TERRAIN_PLAIN: "#3D6B35", "forest": "#2E5C2A",
    TERRAIN_RIVER: "#1C4E79", TERRAIN_MOUNTAIN: "#5D5142",
}
CITY_TYPE_SHORT = {
    CITY_RIVER_MAIN: "滨河主城",
    CITY_PLAIN_SMALL: "平原小城",
    CITY_FORTRESS: "靠山要塞",
}
# 七大阶段
PHASES = [
    ("pre_turn",   "①回合前置判定"),
    ("economic",   "②经济结算阶段"),
    ("operations", "③玩家运营阶段"),
    ("deploy",     "④行军部署阶段"),
    ("tactic",     "⑤双盲战法选择"),
    ("combat",     "⑥战斗结算阶段"),
    ("end_turn",   "⑦回合收尾判定"),
]


class GUIGame:
    def __init__(self):
        self.turn = 0
        self.players = {}
        self.winner = None
        self.phase_idx = 0
        self.logs = []
        # 地图点击操作状态
        self.selected_city = None     # 当前选中的城池key
        self.selected_corps = None    # 当前选中的军团key
        self.moving_corps = None      # 部署阶段：已选中待移动的军团id
        self._reachable = set()       # 可达格集合 {(r,c)}
        self._enemy_cells = set()     # 敌方目标格集合 {(r,c)}
        self.phase_key = "idle"       # 当前阶段模式：idle/operations/deploy/tactic
        self._init_players()
        self._build_ui()

    # ---------- 初始化 ----------
    def _init_players(self):
        for pid, name in [(1, "玩家A"), (2, "玩家B")]:
            p = Player(pid, name)
            p.cities[f"{pid}_river_main"] = City(f"{pid}_river_main", CITY_RIVER_MAIN, p, TERRAIN_RIVER)
            p.cities[f"{pid}_plain"] = City(f"{pid}_plain", CITY_PLAIN_SMALL, p, TERRAIN_PLAIN)
            p.cities[f"{pid}_fortress"] = City(f"{pid}_fortress", CITY_FORTRESS, p, TERRAIN_MOUNTAIN)
            p.cities[f"{pid}_river_main"].garrison.troops = 40
            p.cities[f"{pid}_plain"].garrison.troops = 20
            p.cities[f"{pid}_fortress"].garrison.troops = 20
            # 驻军军团坐标 = 城池格子
            for cid, city in p.cities.items():
                r, cc = self.CITY_GRID_POS[cid]
                city.garrison.row, city.garrison.col = r, cc
            p.bridge_cells = set()   # 浮桥格集合 {(r,c)}
            self.players[pid] = p

    # ---------- UI 构建 ----------
    def _build_ui(self):
        self.root = tk.Tk()
        self.root.title("双人战争对战模拟游戏 · 纯战船地形城池系数版")
        self.root.geometry("1340x980")
        self.root.configure(bg="#2B2B2B")

        # 顶栏
        top = tk.Frame(self.root, bg="#1E1E1E", height=50)
        top.pack(fill=tk.X)
        self.lbl_turn = tk.Label(top, text="回合 0", fg="white", bg="#1E1E1E",
                                 font=("微软雅黑", 14, "bold"))
        self.lbl_turn.pack(side=tk.LEFT, padx=20)
        self.lbl_phase = tk.Label(top, text="准备开始", fg="#FFD700", bg="#1E1E1E",
                                  font=("微软雅黑", 12))
        self.lbl_phase.pack(side=tk.LEFT, padx=20)
        self.btn_next = tk.Button(top, text="开始游戏", command=self.next_phase,
                                  bg="#4CAF50", fg="white", font=("微软雅黑", 11, "bold"),
                                  relief=tk.RAISED, padx=20)
        self.btn_next.pack(side=tk.RIGHT, padx=20)
        # 操作模式提示（地图点击操作引导）
        self.lbl_op_hint = tk.Label(top, text="", fg="#FFD700", bg="#1E1E1E",
                                    font=("微软雅黑", 10, "bold"))
        self.lbl_op_hint.pack(side=tk.RIGHT, padx=20)

        # 中部三栏：玩家A | 日志 | 玩家B
        mid = tk.Frame(self.root, bg="#2B2B2B")
        mid.pack(fill=tk.BOTH, expand=True)

        self.pnl_a = self._build_player_panel(mid, 1)
        self.pnl_a.pack(side=tk.LEFT, fill=tk.Y, padx=(5, 2))
        self._build_log_panel(mid).pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=2)
        self.pnl_b = self._build_player_panel(mid, 2)
        self.pnl_b.pack(side=tk.LEFT, fill=tk.Y, padx=(2, 5))

        # 底部地图
        self._build_map(self.root).pack(fill=tk.X, padx=5, pady=5)

        self._refresh()

    def _build_player_panel(self, parent, pid):
        p = self.players[pid]
        color = "#0D47A1" if pid == 1 else "#8B0000"
        frame = tk.Frame(parent, bg=color, width=280)
        # 标题
        tk.Label(frame, text=p.name, fg="white", bg=color,
                 font=("微软雅黑", 14, "bold")).pack(pady=5)
        # 资源信息
        info = tk.Frame(frame, bg="#333333")
        info.pack(fill=tk.X, padx=5)
        self.__dict__[f"info_{pid}"] = info
        self.lbl_food = {}
        self.lbl_gold = {}
        self.lbl_prestige = {}
        self.lbl_troops = {}
        for key, label_text in [("food", "粮食"), ("gold", "金币"),
                                ("prestige", "威望"), ("troops", "兵量")]:
            row = tk.Frame(info, bg="#333333")
            row.pack(fill=tk.X, padx=5, pady=2)
            tk.Label(row, text=label_text, fg="#AAAAAA", bg="#333333",
                     font=("微软雅黑", 9), width=5).pack(side=tk.LEFT)
            lbl = tk.Label(row, text="0", fg="white", bg="#333333",
                           font=("微软雅黑", 10, "bold"), anchor=tk.E)
            lbl.pack(side=tk.RIGHT)
            self.__dict__[f"lbl_{key}_{pid}"] = lbl

        # 城池列表
        tk.Label(frame, text="── 城池 ────", fg="#FFD700", bg=color,
                 font=("微软雅黑", 9)).pack(fill=tk.X, padx=5)
        city_frame = tk.Frame(frame, bg="#2B2B2B")
        city_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=2)
        self.__dict__[f"city_tree_{pid}"] = self._build_city_tree(city_frame, pid)

        # 军团列表
        tk.Label(frame, text="── 在外军团 ────", fg="#FFD700", bg=color,
                 font=("微软雅黑", 9)).pack(fill=tk.X, padx=5)
        corps_frame = tk.Frame(frame, bg="#2B2B2B")
        corps_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=2)
        self.__dict__[f"corps_tree_{pid}"] = self._build_corps_tree(corps_frame, pid)

        return frame

    def _build_city_tree(self, parent, pid):
        tree = ttk.Treeview(parent, columns=("type", "lv", "troops", "ships", "coef"),
                            show="headings", height=4)
        for col, txt, w in [("type", "城池", 80), ("lv", "等级", 40),
                            ("troops", "驻军", 50), ("ships", "战船", 40),
                            ("coef", "守城系数", 70)]:
            tree.heading(col, text=txt)
            tree.column(col, width=w, anchor=tk.CENTER)
        tree.pack(fill=tk.BOTH, expand=True)
        return tree

    def _build_corps_tree(self, parent, pid):
        tree = ttk.Treeview(parent, columns=("id", "troops", "ships", "terrain", "status"),
                            show="headings", height=4)
        for col, txt, w in [("id", "军团", 70), ("troops", "兵量", 50),
                            ("ships", "战船", 40), ("terrain", "地形", 50),
                            ("status", "状态", 50)]:
            tree.heading(col, text=txt)
            tree.column(col, width=w, anchor=tk.CENTER)
        tree.pack(fill=tk.BOTH, expand=True)
        return tree

    def _build_log_panel(self, parent):
        frame = tk.Frame(parent, bg="#1E1E1E")
        tk.Label(frame, text="战报 / 事件日志", fg="#FFD700", bg="#1E1E1E",
                 font=("微软雅黑", 11, "bold")).pack(pady=5)
        self.log_text = tk.Text(frame, bg="#0D0D0D", fg="#00FF00",
                                font=("Consolas", 9), wrap=tk.WORD,
                                state=tk.DISABLED, relief=tk.FLAT)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        return frame

    def _build_map(self, parent):
        # 扩大地图区域，增加信息面板
        map_frame = tk.Frame(parent, bg="#2B2B2B", height=420)
        map_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # 顶部标题栏
        header = tk.Frame(map_frame, bg="#1E1E1E", height=30)
        header.pack(fill=tk.X)
        tk.Label(header, text="🗺️ 战场地图 - 依地势定城防，凭战船控水域", fg="#FFD700", bg="#1E1E1E",
                 font=("微软雅黑", 11, "bold")).pack(side=tk.LEFT, padx=10)
        
        # 战法状态显示
        self.lbl_tactics = tk.Label(header, text="战法: 未选择 | 未选择", fg="#888888", bg="#1E1E1E",
                                   font=("微软雅黑", 9))
        self.lbl_tactics.pack(side=tk.RIGHT, padx=10)
        
        # 主画布区域
        canvas_container = tk.Frame(map_frame, bg="#2B2B2B")
        canvas_container.pack(fill=tk.BOTH, expand=True)
        
        self.canvas = tk.Canvas(canvas_container, width=1120, height=630, bg="#0A0F1A",
                                highlightthickness=0)
        self.canvas.pack(pady=5, padx=5)
        
        # 鼠标事件绑定
        self.canvas.bind("<Motion>", self._on_map_hover)
        self.canvas.bind("<Button-1>", self._on_map_click)
        self.canvas.bind("<Button-3>", self._on_map_right_click)
        self.canvas.bind("<Double-Button-1>", self._on_map_double_click)
        
        # 悬停信息浮窗
        self.hover_tooltip = None
        self.hover_timer = None
        
        # 底部图例
        legend = tk.Frame(map_frame, bg="#2B2B2B", height=25)
        legend.pack(fill=tk.X)
        self._build_legend(legend)
        
        return map_frame
    
    def _build_legend(self, parent):
        """构建地图图例（网格地形版）"""
        legend_items = [
            ("平原", "#2C5227"),
            ("森林", "#1F421D"),
            ("河流·战船+0.2", "#163A5C"),
            ("山脉·攻-0.3守+0.25", "#453C30"),
            ("🌉 浮桥", "#7A5C3A"),
            ("A方军团", "#1E88E5"),
            ("B方军团", "#E53935"),
            ("🏰 城池", "#FFD700"),
        ]
        
        for i, (text, color) in enumerate(legend_items):
            item_frame = tk.Frame(parent, bg="#2B2B2B")
            item_frame.pack(side=tk.LEFT, padx=8)

            # 颜色块
            tk.Label(item_frame, text="●", fg=color, bg="#2B2B2B",
                    font=("Arial", 12)).pack(side=tk.LEFT)
            # 文字说明
            tk.Label(item_frame, text=text, fg="#CCCCCC", bg="#2B2B2B",
                    font=("微软雅黑", 8)).pack(side=tk.LEFT, padx=2)

    def _terrain_of_cell(self, r, cc):
        """格子实际地形（forest 按平原计算）"""
        t = TERRAIN_GRID_DATA[r][cc]
        return TERRAIN_PLAIN if t == "forest" else t

    def _corps_at_cell(self, r, cc):
        """该格上的在外军团列表 [(pid, corps)]"""
        out = []
        for pid in (1, 2):
            for corps in self.players[pid].corps.values():
                if getattr(corps, "row", None) == r and getattr(corps, "col", None) == cc:
                    out.append((pid, corps))
        return out

    def _city_at_cell(self, r, cc):
        """该格上的城池 (pid, cid, city)，无则None"""
        for pid in (1, 2):
            for cid, city in self.players[pid].cities.items():
                if self.CITY_GRID_POS[cid] == (r, cc):
                    return pid, cid, city
        return None

    def _on_map_hover(self, event):
        """鼠标悬停显示格子/城池/军团信息"""
        cell = self._pixel_to_cell(event.x, event.y)
        if not cell:
            self._hide_tooltip()
            return
        r, cc = cell
        # 军团优先
        corpses = self._corps_at_cell(r, cc)
        if corpses:
            pid, corps = corpses[0]
            info = f"⚔️ {corps.corps_id}（{self.players[pid].name}）\n"
            info += f"兵量: {corps.troops}  战船: {len(corps.warships)}\n"
            info += f"状态: {corps.status}  离城: {corps.away_turns}回合\n"
            info += f"地形: {self._terrain_of_cell(r, cc)}"
            if corps.status == "siege" and corps.target_city:
                info += f"\n攻城目标: {corps.target_city}"
            self._show_tooltip(event, info)
            return
        # 城池
        hit = self._city_at_cell(r, cc)
        if hit:
            pid, cid, city = hit
            info = f"🏰 {CITY_TYPE_SHORT[city.city_type]}（{self.players[pid].name}）\n"
            info += f"等级: Lv{city.level}  驻军: {city.garrison.troops}  战船: {len(city.garrison.warships)}\n"
            info += f"守城系数: +{city.def_bonus_total():.2f}  地形: {city.terrain}\n"
            info += f"状态: {'沦陷' if city.fallen else '正常'}"
            self._show_tooltip(event, info)
            return
        # 普通地形格
        ter = self._terrain_of_cell(r, cc)
        desc = {TERRAIN_PLAIN: "平原（无修正）", TERRAIN_RIVER: "河流（战船+0.2 / 陆兵渡河-0.2）",
                TERRAIN_MOUNTAIN: "山脉（攻-0.3 / 守+0.25，战船禁行）"}.get(ter, ter)
        self._show_tooltip(event, f"({r},{cc}) {desc}")

    def _show_tooltip(self, event, text):
        """显示悬停提示"""
        if self.hover_tooltip:
            self.hover_tooltip.destroy()

        self.hover_tooltip = tk.Toplevel(self.canvas)
        self.hover_tooltip.wm_overrideredirect(True)
        self.hover_tooltip.wm_geometry(f"+{event.x_root+10}+{event.y_root+10}")

        label = tk.Label(self.hover_tooltip, text=text, justify=tk.LEFT,
                        background="#2B2B2B", foreground="white",
                        font=("微软雅黑", 9), padx=5, pady=5,
                        relief=tk.SOLID, borderwidth=1)
        label.pack()

    def _hide_tooltip(self):
        """隐藏悬停提示"""
        if self.hover_tooltip:
            self.hover_tooltip.destroy()
            self.hover_tooltip = None

    def _on_map_click(self, event):
        """地图点击：格子命中。运营阶段点城池弹菜单；部署阶段点军团选中、点格移动/攻城/回城"""
        cell = self._pixel_to_cell(event.x, event.y)
        if not cell:
            return
        r, cc = cell

        # ===== 部署阶段：点格子移动交互 =====
        if self.phase_key == "deploy":
            self._handle_deploy_click(r, cc)
            return

        # ===== 运营阶段：点己方城池弹操作菜单 =====
        if self.phase_key == "operations":
            hit = self._city_at_cell(r, cc)
            if hit:
                pid, cid, city = hit
                self.selected_city = cid
                self._open_city_menu(cid, pid, event.x_root, event.y_root)
                self._refresh()
            return

        # ===== 其他阶段：点城池看信息 =====
        hit = self._city_at_cell(r, cc)
        if hit:
            pid, cid, city = hit
            self.selected_city = cid
            self._show_city_info(city, self.players[pid])
            self._refresh()

    def _on_map_right_click(self, event):
        """右键：任意阶段直接弹城池运营菜单 / 军团快捷菜单"""
        cell = self._pixel_to_cell(event.x, event.y)
        if not cell:
            return
        r, cc = cell
        # 优先军团（部署阶段回城/待命）
        corpses = self._corps_at_cell(r, cc)
        if corpses and corpses[0][0] == 1:
            self.selected_corps = corpses[0][1].corps_id
            self._open_corps_quick_menu(corpses[0][1], event.x_root, event.y_root)
            self._refresh()
            return
        # 城池（己方→运营菜单，敌方→信息）
        hit = self._city_at_cell(r, cc)
        if hit:
            pid, cid, city = hit
            self.selected_city = cid
            if pid == 1 and not city.fallen:
                self._open_city_menu(cid, pid, event.x_root, event.y_root)
            else:
                self._show_city_info(city, self.players[pid])
            self._refresh()
            return
        # 空白右键 → 取消选中
        self._clear_move()
        self._refresh()

    def _on_map_double_click(self, event):
        """双击：等同右键，快速弹城池运营菜单/军团快捷菜单"""
        self._on_map_right_click(event)

    def _open_corps_quick_menu(self, corps, x, y):
        """军团快捷菜单：回城/待命（任意阶段可用）"""
        p = self.players[1]
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label=f"⚔️ {corps.corps_id} · 兵{corps.troops} 船{len(corps.warships)}",
                         state=tk.DISABLED)
        if corps.corps_id not in p.corps:
            menu.post(x, y)
            return
        own = [t for t, c in p.cities.items() if not c.fallen]
        if own:
            home_menu = tk.Menu(self.root, tearoff=0)
            for t in own:
                oc = p.cities[t]
                home_menu.add_command(
                    label=f"🏠 {t}（{CITY_TYPE_SHORT[oc.city_type]} 驻{oc.garrison.troops}）",
                    command=lambda cid=t: self._do_garrison(corps, cid))
            menu.add_cascade(label="🏠 回城 →", menu=home_menu)
        menu.add_command(label="⏸ 原地待命", command=lambda: self._map_hold(corps))
        menu.post(x, y)

    # ---------- 部署阶段点格交互 ----------
    def _handle_deploy_click(self, r, cc):
        """部署阶段点击：选中军团 → 高亮可达格 → 点格移动/攻城/回城"""
        me = self.players[1]   # 本地热座：当前操作玩家A

        # 已选中军团 → 处理目标格
        if self.moving_corps and self.moving_corps in me.corps:
            corps = me.corps[self.moving_corps]
            # 1) 点击敌方城池格 → 攻城
            hit = self._city_at_cell(r, cc)
            if hit and hit[0] != 1 and not hit[2].fallen:
                if (r, cc) in self._enemy_cells:
                    self._do_siege(corps, hit[1], r, cc)
                    return
            # 2) 点击己方城池格 → 回城驻守
            if hit and hit[0] == 1 and not hit[2].fallen:
                if (r, cc) in self._reachable:
                    self._do_garrison(corps, hit[1])
                    return
            # 3) 点击可达空格 → 野战移动
            if (r, cc) in self._reachable and not hit and not self._corps_at_cell(r, cc):
                self._do_move(corps, r, cc)
                return
            # 4) 点击己方军团 → 切换选中
            corpses = self._corps_at_cell(r, cc)
            if corpses and corpses[0][0] == 1:
                self._select_corps(corpses[0][1])
                return
            # 5) 其他 → 取消选中
            self._clear_move()
            self._refresh()
            return

        # 未选中 → 点击己方军团选中
        corpses = self._corps_at_cell(r, cc)
        if corpses and corpses[0][0] == 1:
            self._select_corps(corpses[0][1])
            self._refresh()
            return
        # 点击敌方城池/敌军格 → 提示先选己方军团
        hit = self._city_at_cell(r, cc)
        if hit and hit[0] != 1:
            self._log(f"💡 需先点击己方军团选中，再进攻 {hit[1]}")
            self._refresh()
            return
        enemy_corps = self._corps_at_cell(r, cc)
        if enemy_corps:
            self._log("💡 需先点击己方军团选中，才能与敌军交战")
            self._refresh()
            return
        # 点击己方城池驻军也可分兵提示
        if hit and hit[0] == 1:
            self._log("💡 驻军需先在【运营阶段】分兵组建行军军团")
            self._refresh()

    def _select_corps(self, corps):
        """选中军团并计算可达格/敌方目标格"""
        self.moving_corps = corps.corps_id
        self.selected_corps = corps.corps_id
        rng = 5 if corps.warships else 3   # 舰队5格/陆军3格（曼哈顿）
        has_ship = bool(corps.warships)
        bridges = self.players[1].bridge_cells
        reach, enemy = set(), set()
        r0, c0 = corps.row, corps.col
        enemy_p = self.players[2]
        for dr in range(-rng, rng + 1):
            for dc in range(-rng, rng + 1):
                if abs(dr) + abs(dc) > rng or (dr == 0 and dc == 0):
                    continue
                nr, nc = r0 + dr, c0 + dc
                if not (0 <= nr < self.GRID_ROWS and 0 <= nc < self.GRID_COLS):
                    continue
                ter = self._terrain_of_cell(nr, nc)
                if ter == TERRAIN_MOUNTAIN and has_ship:
                    continue                     # 战船禁行山脉
                if ter == TERRAIN_RIVER and not has_ship and (nr, nc) not in bridges:
                    continue                     # 无船无桥不可入河
                # 敌方城池/敌军格 → 攻城目标
                hit = self._city_at_cell(nr, nc)
                if hit and hit[0] != 1 and not hit[2].fallen:
                    enemy.add((nr, nc))
                    continue
                if self._corps_at_cell(nr, nc) and any(p == 2 for p, _ in self._corps_at_cell(nr, nc)):
                    enemy.add((nr, nc))
                    continue
                # 空格或己方城池格 → 可达
                if not self._corps_at_cell(nr, nc):
                    reach.add((nr, nc))
        self._reachable = reach
        self._enemy_cells = enemy
        self._log(f"🎯 已选中 {corps.corps_id}（移动范围{rng}格），点击绿色格移动 / 红格攻城 / 己方城回城")

    def _clear_move(self):
        self.moving_corps = None
        self.selected_corps = None
        self._reachable = set()
        self._enemy_cells = set()

    def _do_move(self, corps, r, cc):
        me = self.players[1]
        corps.row, corps.col = r, cc
        corps.terrain = self._terrain_of_cell(r, cc)
        corps.on_water = (corps.terrain == TERRAIN_RIVER)
        corps.status = "field"
        corps.away_turns += 1
        self._log(f"[{me.name}] 🏹 {corps.corps_id} 机动至({r},{cc}) {corps.terrain}（离城{corps.away_turns}回合）")
        self._clear_move()
        self._refresh()

    def _do_siege(self, corps, tid, r, cc):
        me = self.players[1]
        corps.status = "siege"
        corps.target_city = tid
        corps.away_turns += 1
        self._log(f"[{me.name}] 🏯 {corps.corps_id} 进攻 {tid}（离城{corps.away_turns}回合）")
        self._clear_move()
        self._refresh()

    def _do_garrison(self, corps, tid):
        me = self.players[1]
        city = me.cities[tid]
        city.garrison.troops += corps.troops
        city.garrison.warships.extend(corps.warships)
        r, cc = self.CITY_GRID_POS[tid]
        city.garrison.row, city.garrison.col = r, cc
        del me.corps[corps.corps_id]
        self._log(f"[{me.name}] 🏠 {corps.corps_id} 回城驻守 {tid}，离城计时清零")
        self._clear_move()
        self._refresh()

    def _map_hold(self, corps):
        me = self.players[1]
        if corps.corps_id not in me.corps:
            return
        corps.away_turns += 1
        self._log(f"[{me.name}] ⏸ {corps.corps_id} 原地待命（离城{corps.away_turns}回合）")
        self._clear_move()
        self._refresh()

    # ===== 网格化地图（参考 index.html 构造：9行×16列）=====
    GRID_ROWS, GRID_COLS = 9, 16
    # 城池格子坐标（镜像对称）
    CITY_GRID_POS = {
        "1_river_main": (3, 6), "1_plain": (2, 2), "1_fortress": (5, 3),
        "2_river_main": (3, 9), "2_plain": (2, 13), "2_fortress": (5, 12),
    }
    TERRAIN_GRID = TERRAIN_GRID_DATA

    def _open_city_menu(self, cid, pid, x, y):
        """根据当前阶段弹出城池操作菜单（快捷档位，一步执行）"""
        p = self.players[pid]
        city = p.cities[cid]
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label=f"🏰 {CITY_TYPE_SHORT[city.city_type]} Lv{city.level} · 驻{city.garrison.troops} 船{len(city.garrison.warships)}",
                         state=tk.DISABLED)

        # 运营阶段：仅己方未沦陷城池可操作
        if self.phase_key == "operations":
            if city.fallen:
                menu.add_command(label="☠ 城池已沦陷，无法运营", state=tk.DISABLED)
            elif pid != 1:
                menu.add_command(label="当前仅玩家A可操作（本地演示）", state=tk.DISABLED)
            else:
                blocked = p.deficit_food or p.deficit_gold
                avail = p.troop_cap() - p.total_troops()
                menu.add_separator()
                # 征兵快捷档位（一步执行，无需输入数字）
                menu.add_command(label=f"🛡 征兵全部（{min(avail, 50)}）",
                                command=lambda: self._map_recruit(cid, min(avail, 50)),
                                state=tk.DISABLED if blocked or avail <= 0 else tk.NORMAL)
                menu.add_command(label=f"🛡 征兵一半（{min(avail//2, 25)}）",
                                command=lambda: self._map_recruit(cid, min(avail//2, 25)),
                                state=tk.DISABLED if blocked or avail//2 <= 0 else tk.NORMAL)
                # 造船直接选型（一步执行）
                menu.add_command(label="🚢 造轻型侦察艇（粮30/金20）",
                                command=lambda: self._map_build_ship(cid, SHIP_LIGHT),
                                state=tk.DISABLED if blocked else tk.NORMAL)
                menu.add_command(label="🚢 造中型突击战船（粮60/金50）",
                                command=lambda: self._map_build_ship(cid, SHIP_MEDIUM),
                                state=tk.DISABLED if blocked else tk.NORMAL)
                menu.add_command(label="🚢 造重型楼船（粮120/金100）",
                                command=lambda: self._map_build_ship(cid, SHIP_HEAVY),
                                state=tk.DISABLED if blocked else tk.NORMAL)
                # 升级/调配
                menu.add_command(label="⏫ 升级城池（+区位系数）",
                                command=lambda: self._map_upgrade_city(cid),
                                state=tk.DISABLED if blocked or city.level >= MAX_CITY_LEVEL else tk.NORMAL)
                menu.add_command(label="🚩 分兵一半组建军团",
                                command=lambda: self._map_deploy(cid),
                                state=tk.DISABLED if city.garrison.troops < 2 else tk.NORMAL)
                menu.add_command(label=f"🌉 搭建浮桥（{BRIDGE_COST_GOLD}金，相邻河流格）",
                                command=lambda: self._map_bridge(cid),
                                state=tk.DISABLED if blocked or p.gold < BRIDGE_COST_GOLD else tk.NORMAL)
        else:
            menu.add_command(label="查看城池信息", command=lambda: self._show_city_info(city, p))
        menu.post(x, y)

    def _map_bridge(self, cid):
        """从城池搭建浮桥到相邻河流格"""
        p = self.players[1]
        if p.gold < BRIDGE_COST_GOLD:
            messagebox.showerror("错误", "金币不足", parent=self.root)
            return
        r, cc = self.CITY_GRID_POS[cid]
        # 找相邻河流格（上下左右）
        candidates = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, cc + dc
            if 0 <= nr < self.GRID_ROWS and 0 <= nc < self.GRID_COLS:
                if TERRAIN_GRID_DATA[nr][nc] == TERRAIN_RIVER and (nr, nc) not in p.bridge_cells:
                    candidates.append((nr, nc))
        if not candidates:
            messagebox.showwarning("提示", "相邻无可搭建浮桥的河流格", parent=self.root)
            return
        nr, nc = candidates[0]
        p.gold -= BRIDGE_COST_GOLD
        p.bridge_cells.add((nr, nc))
        self._log(f"[{p.name}] 🌉 在({nr},{nc})搭建浮桥，消除渡河地形惩罚")
        self._refresh()

    # ========= 地图操作执行（运营阶段，快捷一步）=========
    def _map_recruit(self, cid, n):
        """对指定城池征兵 n 人"""
        p = self.players[1]
        city = p.cities[cid]
        if city.fallen or n <= 0:
            return
        cost_food = n * RECRUIT_COST_FOOD
        cost_gold = n * RECRUIT_COST_GOLD
        if p.food < cost_food or p.gold < cost_gold:
            messagebox.showerror("错误", "资源不足", parent=self.root)
            return
        p.food -= cost_food
        p.gold -= cost_gold
        city.garrison.troops += n
        self._log(f"[{p.name}] 🛡 征兵 {n} → {cid}（耗粮{cost_food}/金{cost_gold}）")
        self._refresh()

    def _map_build_ship(self, cid, st):
        """对指定城池建造指定类型战船"""
        p = self.players[1]
        city = p.cities[cid]
        if city.fallen:
            return
        if not city.can_build(st):
            messagebox.showerror("错误", "该城池无权建造此战船", parent=self.root)
            return
        c = SHIP_COEF[st]
        if p.food < c["cost_food"] or p.gold < c["cost_gold"]:
            messagebox.showerror("错误", "资源不足", parent=self.root)
            return
        p.food -= c["cost_food"]
        p.gold -= c["cost_gold"]
        city.garrison.warships.append(Warship(st))
        name = {"light": "轻型侦察艇", "medium": "中型突击战船", "heavy": "重型楼船"}.get(st, st)
        self._log(f"[{p.name}] 🚢 {city.city_type} 建造 {name}（耗粮{c['cost_food']}/金{c['cost_gold']}）")
        self._refresh()

    def _map_upgrade_city(self, cid):
        """升级指定城池（单回合单城限制）"""
        p = self.players[1]
        city = p.cities[cid]
        if city.fallen or city.level >= MAX_CITY_LEVEL:
            return
        if getattr(p, "_upgraded_this_turn", False):
            messagebox.showwarning("提示", "本回合已升级过城池，单回合单城仅限1次", parent=self.root)
            return
        if p.gold < UPGRADE_COST_GOLD:
            messagebox.showerror("错误", "金币不足", parent=self.root)
            return
        p.gold -= UPGRADE_COST_GOLD
        city.level += 1
        p._upgraded_this_turn = True
        self._log(f"[{p.name}] ⏫ 升级 {cid} → Lv{city.level}")
        self._refresh()

    def _map_deploy(self, cid):
        """从指定城池分兵一半组建行军军团（落在城池格上，部署阶段再点格移动）"""
        p = self.players[1]
        src = p.cities[cid]
        if src.garrison.troops < 2:
            return
        n = src.garrison.troops // 2
        r, cc = self.CITY_GRID_POS[cid]
        terrain = self._terrain_of_cell(r, cc)
        cid_new = f"{p.pid}_corps_{len(p.corps)+1}"
        corps = Corps(p, cid_new, troops=n, terrain=terrain, status="march")
        corps.away_turns = 1
        corps.on_water = (terrain == TERRAIN_RIVER)
        corps.at_city = cid
        corps.row, corps.col = r, cc
        # 平原可带战船（山脉才禁行）
        if src.garrison.warships and terrain != TERRAIN_MOUNTAIN:
            carry = min(len(src.garrison.warships), 1)  # 便捷带1艘
            for _ in range(carry):
                corps.warships.append(src.garrison.warships.pop())
        src.garrison.troops -= n
        p.corps[cid_new] = corps
        self.selected_corps = cid_new
        self._log(f"[{p.name}] 🚩 从 {cid} 分兵 {n} 组建 {cid_new}（落位于({r},{cc})，船{len(corps.warships)}）")
        self._refresh()

    def _show_city_info(self, city, player):
        """显示城池详细信息对话框"""
        dialog = tk.Toplevel(self.root)
        dialog.title(f"{CITY_TYPE_SHORT[city.city_type]} - {player.name}")
        dialog.geometry("350x300")
        dialog.configure(bg="#2B2B2B")
        dialog.grab_set()
        dialog.transient(self.root)

        # 城池信息
        tk.Label(dialog, text=f"{CITY_TYPE_SHORT[city.city_type]}", fg="#FFD700", bg="#2B2B2B",
                 font=("微软雅黑", 14, "bold")).pack(pady=10)

        info_frame = tk.Frame(dialog, bg="#333333")
        info_frame.pack(fill=tk.X, padx=10, pady=5)

        # 城池属性
        tk.Label(info_frame, text=f"等级: Lv{city.level}", fg="white", bg="#333333",
                 font=("微软雅黑", 10)).pack(anchor=tk.W, padx=10, pady=2)
        tk.Label(info_frame, text=f"驻军: {city.garrison.troops}", fg="white", bg="#333333",
                 font=("微软雅黑", 10)).pack(anchor=tk.W, padx=10, pady=2)
        tk.Label(info_frame, text=f"战船: {len(city.garrison.warships)}", fg="white", bg="#333333",
                 font=("微软雅黑", 10)).pack(anchor=tk.W, padx=10, pady=2)
        tk.Label(info_frame, text=f"守城系数: +{city.def_bonus_total():.2f}", fg="white", bg="#333333",
                 font=("微软雅黑", 10)).pack(anchor=tk.W, padx=10, pady=2)
        tk.Label(info_frame, text=f"地形: {city.terrain}", fg="white", bg="#333333",
                 font=("微软雅黑", 10)).pack(anchor=tk.W, padx=10, pady=2)

        # 城池状态
        status = "沦陷" if city.fallen else "正常"
        status_color = "#FF4444" if city.fallen else "#66BB6A"
        tk.Label(info_frame, text=f"状态: {status}", fg=status_color, bg="#333333",
                 font=("微软雅黑", 10, "bold")).pack(anchor=tk.W, padx=10, pady=2)

        # 关闭按钮
        tk.Button(dialog, text="关闭", command=dialog.destroy, bg="#4CAF50", fg="white",
                  font=("微软雅黑", 10, "bold")).pack(pady=10)

    # ---------- 刷新显示 ----------
    def _refresh(self):
        self.lbl_turn.config(text=f"回合 {self.turn}")
        if self.phase_idx < len(PHASES):
            self.lbl_phase.config(text=PHASES[self.phase_idx][1])
        # 更新顶栏操作模式提示
        self._update_op_hint()
        for pid in (1, 2):
            p = self.players[pid]
            self.__dict__[f"lbl_food_{pid}"].config(text=f"{p.food:.0f}")
            self.__dict__[f"lbl_gold_{pid}"].config(text=f"{p.gold:.0f}")
            self.__dict__[f"lbl_prestige_{pid}"].config(text=f"{p.prestige}({p.prestige_coef:+.2f})")
            self.__dict__[f"lbl_troops_{pid}"].config(text=f"{p.total_troops()}/{p.troop_cap()}")
            self._refresh_cities(pid)
            self._refresh_corps(pid)
        self._draw_map()
        self._flush_logs()

    def _update_op_hint(self):
        """更新顶栏操作模式提示"""
        hints = {
            "operations": "🎯 运营模式 · 点击己方城池操作（征兵/造船/升级/调配）",
            "deploy": "🎯 部署模式 · 点击己方军团操作（野战/攻城/回城/待命）",
            "tactic": "🎭 战法选择阶段",
            "idle": "",
        }
        self.lbl_op_hint.config(text=hints.get(self.phase_key, ""))

    def _refresh_cities(self, pid):
        p = self.players[pid]
        tree = self.__dict__[f"city_tree_{pid}"]
        for item in tree.get_children():
            tree.delete(item)
        for cid, c in p.cities.items():
            status = "沦陷" if c.fallen else f"Lv{c.level}"
            tree.insert("", tk.END, values=(
                CITY_TYPE_SHORT[c.city_type],
                status,
                c.garrison.troops,
                len(c.garrison.warships),
                f"+{c.def_bonus_total():.2f}" if not c.fallen else "失效",
            ))

    def _refresh_corps(self, pid):
        p = self.players[pid]
        tree = self.__dict__[f"corps_tree_{pid}"]
        for item in tree.get_children():
            tree.delete(item)
        for cid, corps in p.corps.items():
            tree.insert("", tk.END, values=(
                corps.corps_id,
                corps.troops,
                len(corps.warships),
                corps.terrain[:2],
                corps.status[:4],
            ))

    # ===== 网格坐标换算 =====
    OX, OY = 28, 20      # 网格原点（留出行/列标签空间）
    CELL_W, CELL_H = 68, 64

    def _cell_rect(self, r, cc):
        """格子(r,cc)的像素矩形"""
        x0 = self.OX + cc * self.CELL_W
        y0 = self.OY + r * self.CELL_H
        return x0, y0, x0 + self.CELL_W, y0 + self.CELL_H

    def _cell_center(self, r, cc):
        x0, y0, x1, y1 = self._cell_rect(r, cc)
        return (x0 + x1) / 2, (y0 + y1) / 2

    def _pixel_to_cell(self, x, y):
        """像素坐标→格子坐标，不在网格内返回None"""
        cc = (x - self.OX) // self.CELL_W
        r = (y - self.OY) // self.CELL_H
        if 0 <= r < self.GRID_ROWS and 0 <= cc < self.GRID_COLS:
            return r, cc
        return None

    def _draw_map(self):
        """绘制网格化战场地图（参考HTML版：9×16格子，地形/城池/军团徽章/高亮）"""
        c = self.canvas
        c.delete("all")
        T = TERRAIN_GRID_DATA

        # 部署阶段选中军团的可达格集合
        reachable = getattr(self, "_reachable", set())
        enemy_cells = getattr(self, "_enemy_cells", set())

        # ---- 1. 绘制 9×16 地形网格 ----
        for r in range(self.GRID_ROWS):
            for cc in range(self.GRID_COLS):
                x0, y0, x1, y1 = self._cell_rect(r, cc)
                ter = T[r][cc]
                # 棋盘交替明暗
                base = CELL_COLORS[ter] if (r + cc) % 2 == 0 else CELL_COLORS_HI[ter]
                c.create_rectangle(x0, y0, x1, y1, fill=base, outline="#0A0F1A", width=1)
                # 地形纹理
                if ter == TERRAIN_RIVER:
                    for i in range(2):
                        yy = y0 + 18 + i * 22
                        c.create_line(x0 + 6, yy, x1 - 6, yy, fill="#2E6E9E", width=2)
                elif ter == TERRAIN_MOUNTAIN:
                    pts = [x0 + 14, y1 - 12, x0 + self.CELL_W / 2, y0 + 10, x1 - 14, y1 - 12]
                    c.create_polygon(pts, fill="#6B5D4A", outline="#8A7A63")
                elif ter == "forest":
                    c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="🌲", font=("微软雅黑", 16))

        # ---- 2. 可达格/敌格高亮（部署阶段）----
        for (r, cc) in reachable:
            x0, y0, x1, y1 = self._cell_rect(r, cc)
            c.create_rectangle(x0 + 2, y0 + 2, x1 - 2, y1 - 2, outline="#66BB6A", width=3)
        for (r, cc) in enemy_cells:
            x0, y0, x1, y1 = self._cell_rect(r, cc)
            c.create_rectangle(x0 + 2, y0 + 2, x1 - 2, y1 - 2, outline="#FF5252", width=3)

        # ---- 3. 浮桥标记 ----
        for pid in (1, 2):
            for (r, cc) in getattr(self.players[pid], "bridge_cells", set()):
                x0, y0, x1, y1 = self._cell_rect(r, cc)
                c.create_rectangle(x0 + 4, y0 + 22, x1 - 4, y1 - 22, fill="#7A5C3A",
                                   outline="#3E2F1F", width=1)
                c.create_line(x0 + 4, y0 + 22, x1 - 4, y1 - 22, fill="#5F4630", width=1)
                c.create_line(x0 + 4, y1 - 22, x1 - 4, y0 + 22, fill="#5F4630", width=1)

        # ---- 4. 城池（画在格子上，归属发光边框）----
        self._city_cell = {}    # cid -> (r, cc)
        for pid in (1, 2):
            p = self.players[pid]
            glow = "#42A5F5" if pid == 1 else "#EF5350"
            for cid, city in p.cities.items():
                r, cc = self.CITY_GRID_POS[cid]
                self._city_cell[cid] = (r, cc)
                x0, y0, x1, y1 = self._cell_rect(r, cc)
                # 归属发光（双层边框）
                c.create_rectangle(x0 + 1, y0 + 1, x1 - 1, y1 - 1, outline=glow, width=2)
                c.create_rectangle(x0 + 3, y0 + 3, x1 - 3, y1 - 3, outline=glow, width=1)
                cx, cy = self._cell_center(r, cc)
                if city.fallen:
                    c.create_text(cx, cy - 8, text="🏚", font=("微软雅黑", 15))
                    c.create_text(cx, cy + 12, text="沦陷", fill="#999999", font=("微软雅黑", 7))
                else:
                    c.create_text(cx, cy - 14, text="🏰", font=("微软雅黑", 15))
                    # 城名+等级
                    c.create_text(cx, cy + 1, text=f"{CITY_TYPE_SHORT[city.city_type]}Lv{city.level}",
                                  fill="#FFFFFF", font=("微软雅黑", 7, "bold"))
                    c.create_text(cx, cy + 12, text=f"驻{city.garrison.troops}船{len(city.garrison.warships)}",
                                  fill="#FFF3C4", font=("微软雅黑", 6))
                # 选中高亮
                if self.selected_city == cid:
                    c.create_rectangle(x0 - 2, y0 - 2, x1 + 2, y1 + 2, outline="#FFFF00", width=2)

        # ---- 5. 军团徽章（格子角落胶囊，A左下/B右下）----
        self._corps_pos = {}    # corps_id -> (r, cc)
        for pid in (1, 2):
            p = self.players[pid]
            bcol = "#1E88E5" if pid == 1 else "#E53935"
            # 同格多个军团时错开
            cell_count = {}
            for corps in p.corps.values():
                r, cc = getattr(corps, "row", None), getattr(corps, "col", None)
                if r is None or cc is None:
                    continue
                self._corps_pos[corps.corps_id] = (r, cc)
                k = (r, cc)
                n = cell_count.get(k, 0)
                cell_count[k] = n + 1
                x0, y0, x1, y1 = self._cell_rect(r, cc)
                # A方放左下、B方放右下，多个向上堆叠
                bx = x0 + 16 if pid == 1 else x1 - 16
                by = y1 - 12 - n * 22
                is_sel = (self.selected_corps == corps.corps_id)
                # 状态图标：攻城⚔ / 野战🏹 / 行军➤ / 驻守🏰 / 带战船加⛵
                status_icon = {"siege": "⚔", "field": "🏹", "march": "➤", "garrison": "🏰"}.get(corps.status, "⚔")
                ship_mark = "⛵" if corps.warships else ""
                body = f"{status_icon}{corps.troops}{ship_mark}"
                c.create_rectangle(bx - 20, by - 9, bx + 20, by + 9, fill=bcol,
                                   outline="#FFFF00" if is_sel else "#DDDDDD", width=2 if is_sel else 1)
                c.create_text(bx, by, text=body, fill="white", font=("微软雅黑", 7, "bold"))

        # ---- 6. 行/列坐标标签 ----
        for cc in range(self.GRID_COLS):
            c.create_text(self.OX + cc * self.CELL_W + self.CELL_W / 2, 10,
                          text=str(cc), fill="#666666", font=("微软雅黑", 7))
        for r in range(self.GRID_ROWS):
            c.create_text(14, self.OY + r * self.CELL_H + self.CELL_H / 2,
                          text=str(r), fill="#666666", font=("微软雅黑", 7))

        # ---- 7. 阶段操作提示 ----
        self._draw_op_hint(c)

    def _draw_op_hint(self, c):
        """在地图底部绘制当前阶段的操作提示条"""
        hints = {
            "operations": "🖱 运营：点击己方城池 → 征兵 / 造船 / 升级 / 分兵",
            "deploy": "🖱 部署：点击己方军团选中 → 点击绿色格移动 / 红格攻城 / 己方城回城",
            "tactic": "🎭 战法阶段：使用对话框选择本回合双盲战法",
            "idle": "",
        }
        text = hints.get(self.phase_key, "")
        W = int(self.canvas.cget("width"))
        H = int(self.canvas.cget("height"))
        if text:
            c.create_rectangle(10, H - 26, W - 10, H - 6, fill="#111111", outline="#FFD700", width=1)
            c.create_text(W // 2, H - 16, text=text, fill="#FFD700", font=("微软雅黑", 8, "bold"))

    def _flush_logs(self):
        self.log_text.config(state=tk.NORMAL)
        for line in self.logs:
            color = "#00FF00"
            if "★" in line or "沦陷" in line:
                color = "#FF4444"
            elif "▶" in line:
                color = "#FFD700"
            elif "赤字" in line or "惩罚" in line:
                color = "#FF8800"
            self.log_text.insert(tk.END, line + "\n", color)
            self.log_text.tag_config(color, foreground=color)
        self.logs.clear()
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def _log(self, *lines):
        self.logs.extend(lines)

    # ---------- 阶段流程驱动 ----------
    def next_phase(self):
        if self.winner:
            messagebox.showinfo("对局结束", f"胜者：{self.players[self.winner].name}")
            return
        phase_key = PHASES[self.phase_idx][0]
        self.phase_key = phase_key   # 设置当前操作模式
        handler = getattr(self, f"do_{phase_key}", None)
        if handler:
            handler()
        # 推进阶段索引
        self.phase_idx += 1
        if self.phase_idx >= len(PHASES):
            self.phase_idx = 0  # 新回合循环
        # 更新按钮文字
        if self.phase_idx == 0:
            self.btn_next.config(text="下一回合 ▶")
        elif self.phase_idx in (2, 3, 4):
            self.btn_next.config(text=f"执行 {PHASES[self.phase_idx][1]} ▶")
        else:
            self.btn_next.config(text=f"进入 {PHASES[self.phase_idx][1]} ▶")
        self._refresh()
        if self.winner:
            messagebox.showinfo("对局结束", f"胜者：{self.players[self.winner].name}")

    def do_pre_turn(self):
        self.turn += 1
        self._log(f"\n{'='*50}")
        self._log(f"  第 {self.turn} 回合 · 回合前置判定")
        self._log(f"{'='*50}")
        for pid, p in self.players.items():
            if not p.alive_cities():
                p.alive = False
                self._log(f"{p.name} 已无可用城池，判负！")
                self.winner = 2 if pid == 1 else 1
                return
        for pid, p in self.players.items():
            if p.consecutive_deficit >= 2:
                from warship_game import DEFICIT_CONSECUTIVE_PENALTY
                p.turn_penalty = DEFICIT_CONSECUTIVE_PENALTY
                self._log(f"{p.name} 连续{p.consecutive_deficit}回合赤字，战前衰减 {DEFICIT_CONSECUTIVE_PENALTY}")
            else:
                p.turn_penalty = 0.0
            p.tactic = None

    def do_economic(self):
        self._log("\n--- 经济结算阶段（先扣后产）---")
        for p in self.players.values():
            self._log(f"[{p.name}] 粮食{p.food:.0f} 金币{p.gold:.0f} → 结算中...")
            # economic_phase 需要一个有 players 属性的 game 对象
            logs = economic_phase(self, p)
            self._log(*logs)

    def do_operations(self):
        self._log("\n--- 玩家运营阶段（同步并行）---")
        self._log("🎯 请在【地图】上点击己方城池，弹出操作菜单：征兵 / 造船 / 升级 / 调配")
        self._log("   操作完成后，点击右上角「执行 ③玩家运营阶段」进入下一阶段")
        self.selected_city = None
        self.selected_corps = None
        self._clear_move()
        self._refresh()

    def do_deploy(self):
        self._log("\n--- 行军部署阶段 ---")
        self._log("🎯 点击己方军团选中（绿框=可达格，红框=可攻目标）")
        self._log("   再点击：绿色空格=机动 / 红色敌城=攻城 / 己方城=回城驻守")
        self._log("   操作完成后，点击右上角「执行 ④行军部署阶段」进入下一阶段")
        if not self.players[1].corps:
            self._log("[玩家A] 无在外军团可部署")
        self.selected_city = None
        self.selected_corps = None
        self._clear_move()
        self._refresh()

    def do_tactic(self):
        self._log("\n--- 双盲战法选择阶段 ---")
        for pid in (1, 2):
            p = self.players[pid]
            TacticDialog(self.root, p)
        self._log(f"双方战法已锁定：A={self.players[1].tactic} B={self.players[2].tactic}")

    def _bridge_set_for(self, corps, player):
        """若军团所在格有该玩家浮桥，返回其地形集合（供战斗消除渡河惩罚）"""
        r, cc = getattr(corps, "row", None), getattr(corps, "col", None)
        if r is not None and (r, cc) in getattr(player, "bridge_cells", set()):
            return {TERRAIN_GRID_DATA[r][cc]}
        return set()

    def do_combat(self):
        self._log("\n--- 战斗结算阶段 ---")

        # 威望延迟生效：本回合获得的 pending 威望在此收尾转入正式生效
        for p in self.players.values():
            if p.pending_prestige != 0:
                commit_pending_prestige(p)
                self._log(f"[{p.name}] 威望正式生效: {p.prestige}（系数{p.prestige_coef:+.2f}）")

        self._log(f"战法揭晓 —— {self.players[1].name}:{self.players[1].tactic}  "
                  f"{self.players[2].name}:{self.players[2].tactic}")
        battles = []
        for atk_pid in (1, 2):
            atk = self.players[atk_pid]
            def_player = self.players[2 if atk_pid == 1 else 1]
            for cid, corps in list(atk.corps.items()):
                if corps.status == "siege" and corps.target_city:
                    def_city = def_player.cities.get(corps.target_city)
                    if def_city and not def_city.fallen:
                        battles.append(("siege", corps, def_city.garrison, def_city, atk, def_player))
        # 野战：同格（同row/col）的双方军团遭遇
        a_fields = [c for c in self.players[1].corps.values() if c.status == "field"]
        b_fields = [c for c in self.players[2].corps.values() if c.status == "field"]
        for ac in a_fields:
            for bc in b_fields:
                if (getattr(ac, "row", None) == getattr(bc, "row", None)
                        and getattr(ac, "col", None) == getattr(bc, "col", None)):
                    battles.append(("field", ac, bc, None, self.players[1], self.players[2]))
        if not battles:
            self._log("本回合无交战")
        for kind, atk, def_, city, atk_p, def_p in battles:
            self._log(f"\n▶ {'攻城战' if kind=='siege' else '野战'}: "
                      f"{atk.corps_id}({atk_p.name}) vs {def_.corps_id}({def_p.name})")
            result = resolve_battle(atk, def_, atk_city=None, def_city=city,
                                   atk_bridge=self._bridge_set_for(atk, atk_p),
                                   def_bridge=self._bridge_set_for(def_, def_p))
            self._log(*result["log"])

            # 显示战力明细
            if result.get("atk_base") and result.get("def_base"):
                self._log(f"  📊 战力明细:")
                self._log(f"     攻方: 基数{result['atk_base']:.1f} → 最终{result['atk_final']:.1f}")
                self._log(f"     守方: 基数{result['def_base']:.1f} → 最终{result['def_final']:.1f}")

            # 显示战斗结果弹窗
            BattleResultDialog(self.root, result, kind, atk_p.name, def_p.name)

            if result.get("city_fallen") and city:
                self._log(f"  ★ {city.city_type}({city.city_id}) 沦陷！{def_p.name} 区位系数永久失效")
                city.fallen = True
                city.owner = atk_p
                lose_prestige(def_p, city.city_type)
                gain_prestige(atk_p, city.city_type)
                self._log(f"  威望变动: {atk_p.name}+{CITY_COEF[city.city_type]['prestige']}(下回合生效) "
                          f"{def_p.name}-{CITY_COEF[city.city_type]['prestige']}(→{def_p.prestige_coef:+.2f})")
                # 占领军团切换驻城状态，清零行军计时，落在城池格
                atk.status = "garrison"
                atk.away_turns = 0
                atk.at_city = city.city_id
                cr, cc2 = self.CITY_GRID_POS[city.city_id]
                atk.row, atk.col = cr, cc2
                city.garrison = atk
                if atk.corps_id in atk_p.corps:
                    del atk_p.corps[atk.corps_id]
        for p in self.players.values():
            for corps in p.corps.values():
                if corps.status in ("march", "field", "siege"):
                    corps.away_turns = max(corps.away_turns, 1)

    def do_end_turn(self):
        self._log("\n--- 回合收尾判定 ---")
        # 终局校验：三座城池全部沦陷
        for pid, p in self.players.items():
            fallen_count = sum(1 for c in p.cities.values() if c.fallen)
            if fallen_count == len(p.cities):
                p.alive = False
                p.prestige = 0
                p.prestige_coef = 0.0
                p.pending_prestige = 0
                self.winner = 2 if pid == 1 else 1
                self._log(f"★ {p.name} 三城全沦陷，{self.players[self.winner].name} 获胜！")
                return
        # 状态重置：临时惩罚清零，威望系数保留
        for p in self.players.values():
            p.turn_penalty = 0.0
            p.tactic = None
        self._log("临时地形buff/回合惩罚/战法系数已清零，永久威望系数保留")

    def run(self):
        self.root.mainloop()


# ============================================================
# 运营对话框（征兵/造船/升级/浮桥/调配）
# ============================================================
class OperationsDialog(tk.Toplevel):
    def __init__(self, parent, player, game):
        super().__init__(parent)
        self.player = player
        self.game = game
        self.title(f"{player.name} · 运营阶段")
        self.geometry("420x520")
        self.configure(bg="#2B2B2B")
        self.grab_set()
        self.transient(parent)
        self._build()
        self._refresh_status()

    def _build(self):
        p = self.player
        # 状态栏
        status = tk.Frame(self, bg="#1E1E1E")
        status.pack(fill=tk.X, padx=5, pady=5)
        self.lbl_status = tk.Label(status, text="", fg="white", bg="#1E1E1E",
                                   font=("微软雅黑", 10), justify=tk.LEFT)
        self.lbl_status.pack(padx=5, pady=5)

        blocked = p.deficit_food or p.deficit_gold
        if blocked:
            tk.Label(self, text="⚠ 资源赤字！禁止征兵/造船/升级", fg="#FF4444", bg="#2B2B2B",
                     font=("微软雅黑", 9, "bold")).pack()

        # 操作按钮
        btn_frame = tk.Frame(self, bg="#2B2B2B")
        btn_frame.pack(fill=tk.X, padx=10, pady=5)
        buttons = [
            ("征兵", self._recruit), ("造船", self._build_ship),
            ("升级城池", self._upgrade), ("搭建浮桥", self._bridge),
            ("调配军团", self._deploy),
        ]
        for text, cmd in buttons:
            state = tk.DISABLED if blocked and text in ("征兵", "造船", "升级城池") else tk.NORMAL
            tk.Button(btn_frame, text=text, command=cmd, width=10,
                      bg="#0D47A1" if self.player.pid == 1 else "#8B0000",
                      fg="white", font=("微软雅黑", 9), state=state).pack(side=tk.LEFT, padx=2)

        # 城池/军团列表
        list_frame = tk.Frame(self, bg="#2B2B2B")
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        tk.Label(list_frame, text="城池列表:", fg="#FFD700", bg="#2B2B2B",
                 font=("微软雅黑", 9)).pack(anchor=tk.W)
        self.city_list = tk.Listbox(list_frame, height=5, bg="#1E1E1E", fg="white",
                                    font=("微软雅黑", 8))
        self.city_list.pack(fill=tk.X)
        tk.Label(list_frame, text="军团列表:", fg="#FFD700", bg="#2B2B2B",
                 font=("微软雅黑", 9)).pack(anchor=tk.W, pady=(5, 0))
        self.corps_list = tk.Listbox(list_frame, height=4, bg="#1E1E1E", fg="white",
                                     font=("微软雅黑", 8))
        self.corps_list.pack(fill=tk.X)

        tk.Button(self, text="完成运营", command=self.destroy, bg="#4CAF50", fg="white",
                  font=("微软雅黑", 10, "bold")).pack(pady=10)

    def _refresh_status(self):
        p = self.player
        self.lbl_status.config(text=(
            f"粮食:{p.food:.0f}  金币:{p.gold:.0f}  威望:{p.prestige}({p.prestige_coef:+.2f})\n"
            f"兵量:{p.total_troops()}/{p.troop_cap()}  "
            f"赤字:{'粮' if p.deficit_food else ''}{'金' if p.deficit_gold else ''}"
            f"{'无' if not p.deficit_food and not p.deficit_gold else ''}"
        ))
        self.city_list.delete(0, tk.END)
        for cid, c in p.cities.items():
            status = "沦陷" if c.fallen else f"Lv{c.level}"
            self.city_list.insert(tk.END,
                f"{CITY_TYPE_SHORT[c.city_type]} [{status}] 驻军{c.garrison.troops} 船{len(c.garrison.warships)} 系数+{c.def_bonus_total():.2f}")
        self.corps_list.delete(0, tk.END)
        for cid, corps in p.corps.items():
            self.corps_list.insert(tk.END,
                f"{corps.corps_id} 兵{corps.troops} 船{len(corps.warships)} {corps.terrain} {corps.status} 离城{corps.away_turns}回合")
        self.game._refresh()

    def _recruit(self):
        p = self.player
        avail = p.troop_cap() - p.total_troops()
        if avail <= 0:
            messagebox.showwarning("提示", "兵量已达上限", parent=self)
            return
        n = simpledialog.askinteger("征兵",
            f"可征兵量: {avail}\n单兵消耗: 粮{RECRUIT_COST_FOOD}+金{RECRUIT_COST_GOLD}\n输入数量:",
            parent=self, minvalue=0, maxvalue=avail)
        if not n:
            return
        cost_food = n * RECRUIT_COST_FOOD
        cost_gold = n * RECRUIT_COST_GOLD
        if p.food < cost_food or p.gold < cost_gold:
            messagebox.showerror("错误", "资源不足", parent=self)
            return
        cids = [cid for cid, c in p.cities.items() if not c.fallen]
        cid = self._select_city(cids, "选择驻入城池")
        if not cid:
            return
        p.food -= cost_food
        p.gold -= cost_gold
        p.cities[cid].garrison.troops += n
        self.game._log(f"[{p.name}] 征兵 {n} → {cid}（耗粮{cost_food}/金{cost_gold}）")
        self._refresh_status()

    def _build_ship(self):
        p = self.player
        cids = [cid for cid, c in p.cities.items() if not c.fallen]
        cid = self._select_city(cids, "选择造船城池")
        if not cid:
            return
        city = p.cities[cid]
        options = {"1": (SHIP_LIGHT, "轻型侦察艇"), "2": (SHIP_MEDIUM, "中型突击战船"),
                   "3": (SHIP_HEAVY, "重型攻坚楼船(仅主城)")}
        choice = simpledialog.askstring("造船", "选择: [1]轻型(粮30/金20) [2]中型(粮60/金50) [3]重型(粮120/金100)",
                                        parent=self)
        if not choice or choice not in options:
            return
        st, name = options[choice]
        if not city.can_build(st):
            messagebox.showerror("错误", "该城池无权建造此战船", parent=self)
            return
        c = SHIP_COEF[st]
        if p.food < c["cost_food"] or p.gold < c["cost_gold"]:
            messagebox.showerror("错误", "资源不足", parent=self)
            return
        p.food -= c["cost_food"]
        p.gold -= c["cost_gold"]
        city.garrison.warships.append(Warship(st))
        self.game._log(f"[{p.name}] {city.city_type} 建造 {name}（耗粮{c['cost_food']}/金{c['cost_gold']}）")
        self._refresh_status()

    def _upgrade(self):
        p = self.player
        cids = [cid for cid, c in p.cities.items() if not c.fallen and c.level < MAX_CITY_LEVEL]
        if not cids:
            messagebox.showwarning("提示", "无可升级城池", parent=self)
            return
        cid = self._select_city(cids, f"选择升级城池(耗金{UPGRADE_COST_GOLD})")
        if not cid:
            return
        if p.gold < UPGRADE_COST_GOLD:
            messagebox.showerror("错误", "金币不足", parent=self)
            return
        p.gold -= UPGRADE_COST_GOLD
        p.cities[cid].level += 1
        self.game._log(f"[{p.name}] 升级 {cid} → Lv{p.cities[cid].level}")
        self._refresh_status()

    def _bridge(self):
        p = self.player
        if p.gold < BRIDGE_COST_GOLD:
            messagebox.showerror("错误", f"金币不足(需{BRIDGE_COST_GOLD})", parent=self)
            return
        rid = simpledialog.askstring("浮桥", "河流区域id(如 river_main):", parent=self)
        if not rid:
            return
        p.gold -= BRIDGE_COST_GOLD
        p.bridges.add(rid)
        self.game._log(f"[{p.name}] 搭建浮桥 {rid}")
        self._refresh_status()

    def _deploy(self):
        p = self.player
        cids = [cid for cid, c in p.cities.items() if not c.fallen and c.garrison.troops > 0]
        if not cids:
            messagebox.showwarning("提示", "无可调配城池", parent=self)
            return
        cid = self._select_city(cids, "选择来源城池")
        if not cid:
            return
        src = p.cities[cid]
        n = simpledialog.askinteger("分兵", f"分出兵量(最多{src.garrison.troops}):",
                                    parent=self, minvalue=0, maxvalue=src.garrison.troops)
        if not n:
            return
        terrain = self._select_terrain()
        if not terrain:
            return
        cid_new = f"{p.pid}_corps_{len(p.corps)+1}"
        corps = Corps(p, cid_new, troops=n, terrain=terrain, status="march")
        corps.away_turns = 1
        corps.on_water = (terrain == TERRAIN_RIVER)
        if src.garrison.warships:
            ns = simpledialog.askinteger("战船", f"城池有{len(src.garrison.warships)}艘战船，携带数量:",
                                         parent=self, minvalue=0, maxvalue=len(src.garrison.warships))
            if ns:
                for _ in range(ns):
                    corps.warships.append(src.garrison.warships.pop())
        src.garrison.troops -= n
        p.corps[cid_new] = corps
        self.game._log(f"[{p.name}] 从 {cid} 分兵 {n} 组建 {cid_new}（{terrain}，船{len(corps.warships)}）")
        self._refresh_status()

    def _select_city(self, cids, title):
        if not cids:
            return None
        win = tk.Toplevel(self)
        win.title(title)
        win.geometry("300x250")
        win.grab_set()
        result = {"val": None}
        listbox = tk.Listbox(win, height=8)
        for cid in cids:
            c = self.player.cities[cid]
            listbox.insert(tk.END, f"{cid} ({CITY_TYPE_SHORT[c.city_type]})")
        listbox.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        def on_ok():
            sel = listbox.curselection()
            if sel:
                result["val"] = cids[sel[0]]
            win.destroy()
        tk.Button(win, text="确定", command=on_ok).pack(pady=5)
        win.wait_window()
        return result["val"]

    def _select_terrain(self):
        win = tk.Toplevel(self)
        win.title("选择地形")
        win.geometry("260x150")
        win.grab_set()
        result = {"val": None}
        tk.Label(win, text="目标地形:", font=("微软雅黑", 10)).pack(pady=5)
        options = [("平原", TERRAIN_PLAIN), ("河流", TERRAIN_RIVER), ("山脉(战船禁行)", TERRAIN_MOUNTAIN)]
        for txt, val in options:
            tk.Radiobutton(win, text=txt, value=val, variable=tk.StringVar(),
                           command=lambda v=val: result.update(val=v)).pack(anchor=tk.W, padx=30)
        tk.Button(win, text="确定", command=win.destroy).pack(pady=10)
        win.wait_window()
        return result["val"]


# ============================================================
# 行军部署对话框
# ============================================================
class DeployDialog(tk.Toplevel):
    def __init__(self, parent, player, game):
        super().__init__(parent)
        self.player = player
        self.game = game
        self.title(f"{player.name} · 行军部署")
        self.geometry("420x400")
        self.configure(bg="#2B2B2B")
        self.grab_set()
        self.transient(parent)
        self._build()

    def _build(self):
        tk.Label(self, text="选择军团进行部署:", fg="#FFD700", bg="#2B2B2B",
                 font=("微软雅黑", 11, "bold")).pack(pady=10)
        self.listbox = tk.Listbox(self, height=8, bg="#1E1E1E", fg="white",
                                  font=("微软雅黑", 9))
        for cid, corps in self.player.corps.items():
            self.listbox.insert(tk.END,
                f"{corps.corps_id} 兵{corps.troops} 船{len(corps.warships)} {corps.terrain} {corps.status}")
        self.listbox.pack(fill=tk.X, padx=20, pady=5)

        btn_frame = tk.Frame(self, bg="#2B2B2B")
        btn_frame.pack(pady=10)
        for text, cmd in [("野战推进", self._field), ("攻城", self._siege),
                          ("回城驻守", self._garrison), ("原地待命", self._hold)]:
            tk.Button(btn_frame, text=text, command=cmd, width=10,
                      bg="#37474F", fg="white", font=("微软雅黑", 9)).pack(side=tk.LEFT, padx=3)
        tk.Button(self, text="完成部署", command=self.destroy, bg="#4CAF50", fg="white",
                  font=("微软雅黑", 10, "bold")).pack(pady=10)

    def _selected_corps(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showwarning("提示", "请先选择军团", parent=self)
            return None
        cids = list(self.player.corps.keys())
        return cids[sel[0]]

    def _refresh_list(self):
        self.listbox.delete(0, tk.END)
        for cid, corps in self.player.corps.items():
            self.listbox.insert(tk.END,
                f"{corps.corps_id} 兵{corps.troops} 船{len(corps.warships)} {corps.terrain} {corps.status}")

    def _field(self):
        cid = self._selected_corps()
        if not cid:
            return
        corps = self.player.corps[cid]
        corps.status = "field"
        corps.away_turns += 1
        self.game._log(f"[{self.player.name}] {cid} 野战推进（离城{corps.away_turns}回合）")
        self._refresh_list()

    def _siege(self):
        cid = self._selected_corps()
        if not cid:
            return
        enemy = self.game.players[2 if self.player.pid == 1 else 1]
        targets = [t for t, c in enemy.cities.items() if not c.fallen]
        if not targets:
            messagebox.showwarning("提示", "无可攻城池", parent=self)
            return
        win = tk.Toplevel(self)
        win.title("选择攻城目标")
        win.geometry("300x200")
        win.grab_set()
        result = {"val": None}
        lb = tk.Listbox(win, height=6)
        for t in targets:
            c = enemy.cities[t]
            lb.insert(tk.END, f"{t} ({CITY_TYPE_SHORT[c.city_type]}) 驻军{c.garrison.troops}")
        lb.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        def on_ok():
            sel = lb.curselection()
            if sel:
                result["val"] = targets[sel[0]]
            win.destroy()
        tk.Button(win, text="确定", command=on_ok).pack(pady=5)
        win.wait_window()
        if not result["val"]:
            return
        corps = self.player.corps[cid]
        corps.terrain = TERRAIN_PLAIN
        corps.on_water = False
        corps.status = "siege"
        corps.target_city = result["val"]
        corps.away_turns += 1
        self.game._log(f"[{self.player.name}] {cid} 攻城 → {result['val']}")
        self._refresh_list()

    def _garrison(self):
        cid = self._selected_corps()
        if not cid:
            return
        own = [t for t, c in self.player.cities.items() if not c.fallen]
        if not own:
            return
        win = tk.Toplevel(self)
        win.title("选择回城")
        win.geometry("300x200")
        win.grab_set()
        result = {"val": None}
        lb = tk.Listbox(win, height=6)
        for t in own:
            lb.insert(tk.END, f"{t} ({CITY_TYPE_SHORT[self.player.cities[t].city_type]})")
        lb.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        def on_ok():
            sel = lb.curselection()
            if sel:
                result["val"] = own[sel[0]]
            win.destroy()
        tk.Button(win, text="确定", command=on_ok).pack(pady=5)
        win.wait_window()
        if not result["val"]:
            return
        corps = self.player.corps[cid]
        city = self.player.cities[result["val"]]
        city.garrison.troops += corps.troops
        city.garrison.warships.extend(corps.warships)
        del self.player.corps[cid]
        self.game._log(f"[{self.player.name}] {cid} 回城驻守 {result['val']}，清零离城计时")
        self._refresh_list()

    def _hold(self):
        cid = self._selected_corps()
        if not cid:
            return
        corps = self.player.corps[cid]
        corps.away_turns += 1
        self.game._log(f"[{self.player.name}] {cid} 原地待命（离城{corps.away_turns}回合）")
        self._refresh_list()


# ============================================================
# 双盲战法选择对话框
# ============================================================
class TacticDialog(tk.Toplevel):
    def __init__(self, parent, player):
        super().__init__(parent)
        self.player = player
        self.title(f"{player.name} · 双盲战法选择")
        self.geometry("380x280")
        self.configure(bg="#1E1E1E")
        self.grab_set()
        self.transient(parent)
        self._build()

    def _build(self):
        tk.Label(self, text=f"{self.player.name} 请秘密选择本回合战法", fg="#FFD700", bg="#1E1E1E",
                 font=("微软雅黑", 12, "bold")).pack(pady=15)
        tk.Label(self, text="（对方不可见，选择后将清屏保护）", fg="#888888", bg="#1E1E1E",
                 font=("微软雅黑", 8)).pack()

        frame = tk.Frame(self, bg="#1E1E1E")
        frame.pack(pady=20)
        tk.Button(frame, text="全歼模式\n激进攻坚·破城决胜\n败方全军清零",
                  command=lambda: self._select(TACTIC_ANNIHILATE),
                  bg="#B71C1C", fg="white", font=("微软雅黑", 10, "bold"),
                  width=16, height=4, justify=tk.CENTER).pack(side=tk.LEFT, padx=10)
        tk.Button(frame, text="半数逃跑模式\n稳健拉扯·保存主力\n败方留存残兵",
                  command=lambda: self._select(TACTIC_FLEE),
                  bg="#1B5E20", fg="white", font=("微软雅黑", 10, "bold"),
                  width=16, height=4, justify=tk.CENTER).pack(side=tk.LEFT, padx=10)

    def _select(self, tactic):
        self.player.tactic = tactic
        # 清屏保护隐私
        for w in self.winfo_children():
            w.destroy()
        tk.Label(self, text="✓ 战法已锁定", fg="#4CAF50", bg="#1E1E1E",
                 font=("微软雅黑", 14, "bold")).pack(expand=True)
        self.after(800, self.destroy)


# ============================================================
# 战斗结果弹窗
# ============================================================
class BattleResultDialog(tk.Toplevel):
    def __init__(self, parent, result, battle_type, atk_name, def_name):
        super().__init__(parent)
        self.title(f"战斗结果 - {'攻城战' if battle_type == 'siege' else '野战'}")
        self.geometry("520x450")
        self.configure(bg="#1E1E1E")
        self.grab_set()
        self.transient(parent)
        self._build(result, battle_type, atk_name, def_name)

    def _build(self, result, battle_type, atk_name, def_name):
        # 标题
        title_text = f"{'🏰 攻城战' if battle_type == 'siege' else '⚔️ 野战'}"
        tk.Label(self, text=title_text, fg="#FFD700", bg="#1E1E1E",
                 font=("微软雅黑", 14, "bold")).pack(pady=10)

        # 双方信息
        info_frame = tk.Frame(self, bg="#2B2B2B")
        info_frame.pack(fill=tk.X, padx=10, pady=5)

        # 攻方信息
        atk_frame = tk.Frame(info_frame, bg="#1E3A5F")
        atk_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
        tk.Label(atk_frame, text=f"攻方: {atk_name}", fg="#42A5F5", bg="#1E3A5F",
                 font=("微软雅黑", 10, "bold")).pack(pady=5)
        tk.Label(atk_frame, text=f"战力基数: {result.get('atk_base', 0):.1f}", fg="white", bg="#1E3A5F",
                 font=("微软雅黑", 9)).pack()
        tk.Label(atk_frame, text=f"最终战力: {result.get('atk_final', 0):.1f}", fg="white", bg="#1E3A5F",
                 font=("微软雅黑", 9)).pack()

        # 守方信息
        def_frame = tk.Frame(info_frame, bg="#5F1E1E")
        def_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
        tk.Label(def_frame, text=f"守方: {def_name}", fg="#EF5350", bg="#5F1E1E",
                 font=("微软雅黑", 10, "bold")).pack(pady=5)
        tk.Label(def_frame, text=f"战力基数: {result.get('def_base', 0):.1f}", fg="white", bg="#5F1E1E",
                 font=("微软雅黑", 9)).pack()
        tk.Label(def_frame, text=f"最终战力: {result.get('def_final', 0):.1f}", fg="white", bg="#5F1E1E",
                 font=("微软雅黑", 9)).pack()

        # 战斗详情
        detail_frame = tk.Frame(self, bg="#2B2B2B")
        detail_frame.pack(fill=tk.X, padx=10, pady=5)

        # 战法信息
        tactic_info = result.get("log", [""])[0] if result.get("log") else ""
        if tactic_info:
            tk.Label(detail_frame, text=tactic_info, fg="#FFD700", bg="#2B2B2B",
                     font=("微软雅黑", 9), wraplength=480).pack(pady=2)

        # 战力比值
        if result.get("atk_final") and result.get("def_final"):
            atk_val = result["atk_final"]
            def_val = result["def_final"]
            ratio = min(atk_val, def_val) / max(atk_val, def_val) if max(atk_val, def_val) > 0 else 0
            tk.Label(detail_frame, text=f"战力比值(弱/强): {ratio:.3f}", fg="#80CBC4", bg="#2B2B2B",
                     font=("微软雅黑", 9)).pack(pady=2)

        # 胜负结果
        winner = result.get("winner", "unknown")
        if winner == "attacker":
            winner_text = f"🏆 攻方 ({atk_name}) 获胜！"
            winner_color = "#66BB6A"
        elif winner == "defender":
            winner_text = f"🏆 守方 ({def_name}) 获胜！"
            winner_color = "#66BB6A"
        else:
            winner_text = "平局"
            winner_color = "#FFD700"

        tk.Label(detail_frame, text=winner_text, fg=winner_color, bg="#2B2B2B",
                 font=("微软雅黑", 12, "bold")).pack(pady=10)

        # 城池沦陷信息
        if result.get("city_fallen"):
            city = result.get("def_city")
            if city:
                tk.Label(detail_frame, text=f"🏰 {city.city_type} 沦陷！", fg="#FF4444", bg="#2B2B2B",
                         font=("微软雅黑", 11, "bold")).pack(pady=5)

        # 确定按钮
        tk.Button(self, text="确定", command=self.destroy, bg="#4CAF50", fg="white",
                  font=("微软雅黑", 10, "bold")).pack(pady=10)


# ============================================================
# 入口
# ============================================================
if __name__ == "__main__":
    GUIGame().run()
