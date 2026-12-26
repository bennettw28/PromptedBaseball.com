import streamlit as st
from src.queries.pitcher_stats import get_pitcher_list
from src.queries.batter_stats import get_batter_list, get_last_x_games_by_id, get_switch_hitters
from src.queries.plate_appearance_stats import get_pa_sentence

st.set_page_config(page_title="PromptedBaseball", layout="wide")
import unicodedata

def strip_accents(text): #Takes accents off of names
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))

def fmt_rate(x): #Formats Stats
    return f"{x:.3f}".lstrip("0")

HITTER_STATS = ["AVG", "HR"]
ARM_SLOTS = ["submarine", "sidearm", "low three-quarters", "three-quarters", "over the top"]
LEANS_ON = ["4-seam fastball", "sinker", "cutter", "slider", "sweeper", "curveball", "knuckle curve", "changeup", "splitter"]
PITCHER_STYLES = ["strikeout", "ground ball", "fly ball"]
SPRAY_OPTIONS = ["pull", "oppo"]
BATTED_BALL_OPTIONS = ["ground ball", "line drive", "fly ball"]
APPROACH_OPTIONS = ["patient", "chase"]
HANDS = ["any", "right", "left"]
OUTS_OPTIONS = ["0", "1", "2"]
INNING_OPTIONS = [str(i) for i in range(1, 10)] + ["extra innings"]
COUNT_OPTIONS = [f"{b}-{s}" for s in range(3) for b in range(4)]
BASE_ORDER = ["1B", "2B", "3B"]
BASE_NAMES = {"1B": "1st", "2B": "2nd", "3B": "3rd"}
DEFAULT_HITTER = "Nico Hoerner (CHC)"
DEFAULT_PITCHER = "Chris Bassitt (BAL)"
PITCHER_SAMPLE_SENTENCE = "Chris Bassitt (BAL) has allowed a .648 OPS, 8-for-35, .229 AVG in his last 40 batters faced against left-handed pull fly ball hitters with runners in scoring position and 2 outs."

if "stat_ids" not in st.session_state:
    st.session_state.stat_ids = [0]
    st.session_state.next_stat_id = 1
    st.session_state["stat_0"] = "AVG"

if "base_combos" not in st.session_state:
    st.session_state.base_pending = []
    st.session_state.base_combos = [("2B",), ("3B",), ("1B", "2B"), ("1B", "3B"), ("2B", "3B"), ("1B", "2B", "3B")]

def add_stat():
    st.session_state.stat_ids.append(st.session_state.next_stat_id)
    st.session_state.next_stat_id += 1

def remove_stat(stat_id):
    st.session_state.stat_ids.remove(stat_id)

def toggle_base(base):
    if base in st.session_state.base_pending:
        st.session_state.base_pending.remove(base)
    else:
        st.session_state.base_pending.append(base)

def add_combo():
    combo = tuple(sorted(st.session_state.base_pending, key=BASE_ORDER.index))
    if combo not in st.session_state.base_combos:
        st.session_state.base_combos.append(combo)
    st.session_state.base_pending = []

def remove_combo(index):
    st.session_state.base_combos.pop(index)

def combo_label(combo):
    if len(combo) == 0:
        return "bases empty"
    if len(combo) == 3:
        return "bases loaded"
    return " & ".join(BASE_NAMES[b] for b in combo)

def what_to_show_card(window_label, default_window):
    with st.container(border=True, height=300):
        st.subheader("2. What to show")
        st.markdown("**Stats**")
        st.caption("OPS and H/AB always show. Add more below.")
        stat_cols = st.columns([1.6, 0.6] * len(st.session_state.stat_ids) + [1.2, 1], vertical_alignment="center")
        for i, stat_id in enumerate(st.session_state.stat_ids):
            stat_cols[2 * i].selectbox("Stat", HITTER_STATS, key=f"stat_{stat_id}", label_visibility="collapsed")
            stat_cols[2 * i + 1].button("✕", key=f"remove_{stat_id}", on_click=remove_stat, args=(stat_id,))
        stat_cols[-2].button("+ Add", on_click=add_stat)
        return st.number_input(window_label, min_value=1, value=default_window)

def game_situation_card():
    with st.container(border=True):
        st.subheader("3. Game situation")
        season_type = st.radio("Season type", ["Regular season", "Playoffs"], horizontal=True)
        st.divider()

        bases_col, situation_col = st.columns([1.3, 1], gap="large")

        with bases_col:
            st.markdown("**Runners on base**")
            diamond_col, combo_col = st.columns([1.2, 1])
            with diamond_col:
                top = st.columns(3)
                mid = st.columns(3)
                bot = st.columns(3)
                for col, base in ((top[1], "2B"), (mid[0], "3B"), (mid[2], "1B")):
                    col.button(
                        BASE_NAMES[base],
                        key=f"base_{base}",
                        type="primary" if base in st.session_state.base_pending else "secondary",
                        on_click=toggle_base,
                        args=(base,),
                        use_container_width=True
                    )
                bot[1].button("Home", key="base_home", disabled=True, use_container_width=True)
                st.button("Add combination", on_click=add_combo)
            with combo_col:
                st.caption("Selected")
                for i, combo in enumerate(st.session_state.base_combos):
                    st.button(f"{combo_label(combo)} ✕", key=f"combo_{i}", on_click=remove_combo, args=(i,), use_container_width=True)

        with situation_col:
            outs = st.pills("Outs", OUTS_OPTIONS, selection_mode="multi", default=["2"])
            inning = st.pills("Inning", INNING_OPTIONS, selection_mode="multi")
            count_top = st.pills("Count", COUNT_OPTIONS[:6], selection_mode="multi", key="count_top")
            count_bottom = st.pills("Count bottom", COUNT_OPTIONS[6:], selection_mode="multi", key="count_bottom", label_visibility="collapsed")
            count = count_top + count_bottom
    return season_type, outs, inning, count

@st.cache_data #this remembers the batters and pitchers list so it doesnt need to re run every click
def load_pitchers(): 
    df = get_pitcher_list()
    df['display_name'] = df.apply(
        lambda r: strip_accents(r['player_name'].split(", ")[1] + " " + r['player_name'].split(", ")[0]) + " (" + r['team'] + ")",
        axis=1 #Axis =1 tells the function to work across each row not each column
    ) # the 0 and one turn the name from Webb, Logan to Logan Webb, with the , as the split
    return df
@st.cache_data
def load_switch_hitters():
    return get_switch_hitters()

@st.cache_data 
def load_batters():
    df = get_batter_list()
    df['display_name'] = df.apply(
        lambda r: strip_accents((r['name_first'] + " " + r['name_last']).title()) + " (" + r['team'] + ")",
        axis=1
    )
    return df

pitchers = load_pitchers()
batters = load_batters()
switch_hitters = load_switch_hitters()

#everything above this just grabs the pitchers/batters lists from the functions get_pitcher_list() and formats to be First Last

tab1, tab2, tab3 = st.tabs(["Prompt", "Coming Soon", "About Me"])

with tab1:
    st.header("How has a player performed recently?")

    player_type = st.radio("Player type", ["Pitcher", "Hitter"], horizontal=True)

    if player_type == "Pitcher":
        result_box = st.container(border=True)

        row1_left, row1_right = st.columns(2)

        with row1_left:
            with st.container(border=True, height=300):
                st.subheader("1. Who")
                pitcher_who_side = st.radio("Pitcher or team", ["Pitcher", "Pitching team"], horizontal=True, label_visibility="collapsed")
                pitcher_hand = "any"
                if pitcher_who_side == "Pitcher":
                    pitcher_names = sorted(pitchers['display_name'])
                    default_index = pitcher_names.index(DEFAULT_PITCHER) if DEFAULT_PITCHER in pitcher_names else 0
                    selected_name = st.selectbox("Pitcher", pitcher_names, index=default_index, label_visibility="collapsed")
                else:
                    selected_name = st.selectbox("Pitching team", sorted(pitchers['team'].unique()), label_visibility="collapsed")
                    pitcher_hand = st.selectbox("Pitcher handedness", HANDS)

        with row1_right:
            num_batters = what_to_show_card("Last batters faced", 40)

        season_type, outs, inning, count = game_situation_card()

        with st.container(border=True):
            st.subheader("4. Batter faced")
            batter_faced_side = st.radio("Batter faced side", ["Batter", "Batting team"], horizontal=True, label_visibility="collapsed")
            faced_batters = []
            faced_team = "Any team"
            spray = []
            batted_ball = []
            approach = []
            faced_hand = "any"
            if batter_faced_side == "Batter":
                faced_batters = st.multiselect("Opposing batters", sorted(batters['display_name']), placeholder="Any batter", label_visibility="collapsed")
            else:
                faced_team = st.selectbox("Opposing batting team", ["Any team"] + sorted(batters['team'].unique()), label_visibility="collapsed")
                f1, f2 = st.columns(2, gap="large")
                spray = f1.pills("Spray", SPRAY_OPTIONS, selection_mode="multi", default=["pull"])
                batted_ball = f1.pills("Batted ball", BATTED_BALL_OPTIONS, selection_mode="multi", default=["fly ball"])
                approach = f2.pills("Approach", APPROACH_OPTIONS, selection_mode="multi")
                faced_hand = f2.selectbox("Batter handedness", HANDS, index=HANDS.index("left"))

        with result_box:
            st.caption("RESULT")
            st.markdown(f"### {PITCHER_SAMPLE_SENTENCE}")
            st.caption("Sample sentence. The numbers are placeholders until the backend is built.")
            st.button("Get stats", type="primary", key="pitcher_get_stats")
    else:
        result_box = st.container(border=True)

        row1_left, row1_right = st.columns(2)

        with row1_left:
            with st.container(border=True, height=300):
                st.subheader("1. Who")
                batter_side = st.radio("Batter side", ["Hitter", "Hitting team"], horizontal=True, label_visibility="collapsed")
                batter_hand = "any"
                if batter_side == "Hitter":
                    hitter_names = sorted(batters['display_name'])
                    default_index = hitter_names.index(DEFAULT_HITTER) if DEFAULT_HITTER in hitter_names else 0
                    selected_name = st.selectbox("Hitter", hitter_names, index=default_index, label_visibility="collapsed")
                    batter_id = batters[batters['display_name'] == selected_name]['batter'].iloc[0]
                    if batter_id in switch_hitters:
                        batter_hand = st.selectbox("Batter handedness", HANDS)
                else:
                    selected_name = st.selectbox("Hitting team", sorted(batters['team'].unique()), label_visibility="collapsed")
                    batter_hand = st.selectbox("Batter handedness", HANDS)

        with row1_right:
            num_pa = what_to_show_card("Last plate appearances", 40)

        season_type, outs, inning, count = game_situation_card()

        with st.container(border=True):
            st.subheader("4. Pitcher faced")
            pitcher_side = st.radio("Pitcher side", ["Pitcher", "Pitching team"], horizontal=True, label_visibility="collapsed")
            arm_slots = []
            styles = []
            leans_on = []
            pitcher_hand = "any"
            opponents = []
            opponent = "Any team"
            if pitcher_side == "Pitcher":
                opponents = st.multiselect("Opposing pitchers", sorted(pitchers['display_name']), placeholder="Any pitcher", label_visibility="collapsed")
            else:
                opponent = st.selectbox("Opposing team", ["Any team"] + sorted(pitchers['team'].unique()), label_visibility="collapsed")
                f1, f2 = st.columns(2, gap="large")
                arm_slots = f1.pills("Arm slot", ARM_SLOTS, selection_mode="multi", default=["sidearm"])
                styles = f1.pills("Style", PITCHER_STYLES, selection_mode="multi", default=["ground ball"])
                pitcher_hand = f1.selectbox("Pitcher handedness", HANDS, index=HANDS.index("right"))
                leans_1 = f2.pills("Leans on", LEANS_ON[:3], selection_mode="multi", default=["sinker"], key="leans_1")
                leans_2 = f2.pills("Leans on 2", LEANS_ON[3:6], selection_mode="multi", key="leans_2", label_visibility="collapsed")
                leans_3 = f2.pills("Leans on 3", LEANS_ON[6:], selection_mode="multi", key="leans_3", label_visibility="collapsed")
                leans_on = leans_1 + leans_2 + leans_3
        with result_box:
            st.caption("RESULT")
            if st.button("Get stats", type="primary", key="hitter_get_stats"):
                if batter_side == "Hitter":
                    player_id = int(batters[batters['display_name'] == selected_name]['batter'].iloc[0])
                    hitting_team = None
                else:
                    player_id = None
                    hitting_team = selected_name
                stats = [st.session_state[f"stat_{i}"] for i in st.session_state.stat_ids]
                pitcher_ids = [int(p) for p in pitchers[pitchers['display_name'].isin(opponents)]['pitcher']]
                pitching_team = None if opponent == "Any team" else opponent
                sentence = get_pa_sentence(
                    player_id, selected_name, num_pa,
                    pitcher_hand=pitcher_hand,
                    game_type=season_type.lower(),
                    outs=outs,
                    innings=inning,
                    base_combos=st.session_state.base_combos,
                    arm_slots=arm_slots,
                    leans_on=leans_on,
                    styles=styles,
                    stats=stats,
                    batter_hand=batter_hand,
                    pitcher_ids=pitcher_ids,
                    pitcher_names=opponents,
                    pitching_team=pitching_team,
                    hitting_team=hitting_team,
                    counts=count,
                )
                st.markdown(f"### {sentence}")
with tab2:
    st.header("Coming Soon")
    st.write("More features on the way.")

with tab3:
    st.header("About Me")
    st.write("This is the MVP.")