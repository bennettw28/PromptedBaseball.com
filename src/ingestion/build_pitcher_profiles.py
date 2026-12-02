import sqlite3
import pandas as pd

DB_PATH = "data/promptedbaseball.db"

conn = sqlite3.connect(DB_PATH)
pitches = pd.read_sql("SELECT pitcher, pitch_type FROM pitches WHERE pitch_type IS NOT NULL", conn)

counts = pitches.groupby(["pitcher", "pitch_type"]).size().unstack(fill_value=0) #df 1 row per pitcher 1 col per pitch type
total = counts.sum(axis=1) #1 row per pitcher showing total pitches

profiles = counts.div(total, axis=0).add_prefix("usage_") # add_prefix puts usage infront of every column name
profiles["pitches_thrown"] = total #sets pitches thrown as total
order = pd.read_sql("SELECT game_pk, at_bat_number, pitch_number, inning_topbot, pitcher FROM pitches", conn)
order = order.sort_values(["game_pk", "at_bat_number", "pitch_number"])

starters = order.groupby(["game_pk", "inning_topbot"]).head(1)
games = order.groupby("pitcher")["game_pk"].nunique()
starts = starters.groupby("pitcher").size()

role = pd.DataFrame({"games": games, "starts": starts.reindex(games.index, fill_value=0)})
role["start_pct"] = role["starts"] / role["games"]
role["role"] = role["start_pct"].apply(lambda p: "starter" if p >= 0.5 else "reliever")

profiles = profiles.join(role)

main_pitches = ["FF", "SI", "FC", "SL", "ST", "CU", "KC", "CH", "FS"]

for pitch in main_pitches:
    profiles["leans_" + pitch] = 0

cutoff_rows = []
for r in ["starter", "reliever"]:
    in_pool = (profiles["role"] == r) & (profiles["pitches_thrown"] >= 200)
    for pitch in main_pitches:
        col = "usage_" + pitch
        cutoff = profiles[in_pool & (profiles[col] > 0)][col].quantile(0.8)
        cutoff_rows.append({"role": r, "pitch": pitch, "cutoff": cutoff})
        profiles.loc[in_pool & (profiles[col] >= cutoff), "leans_" + pitch] = 1 #row before the comma, column after

pd.DataFrame(cutoff_rows).to_sql("pitch_cutoffs", conn, if_exists="replace", index=False)

arm = pd.read_sql("SELECT pitcher, arm_angle FROM pitches WHERE arm_angle IS NOT NULL", conn)
arm_stats = arm.groupby("pitcher")["arm_angle"].agg(["median", "count"])
arm_stats = arm_stats[arm_stats["count"] >= 30]
arm_stats["median"] = arm_stats["median"].round(1)
arm_bins = [-200, -40.05, 18.25, 30.55, 52.35, 200]
arm_labels = ["submarine", "sidearm", "low three-quarters", "three-quarters", "over the top"]
arm_stats["arm_slot"] = pd.cut(arm_stats["median"], bins=arm_bins, labels=arm_labels)

profiles["median_arm_angle"] = arm_stats["median"]
profiles["arm_slot"] = arm_stats["arm_slot"].astype(object)

pas = pd.read_sql("SELECT pitcher, events FROM plate_appearances", conn)
bbs = pd.read_sql("SELECT pitcher, bb_type FROM pitches WHERE bb_type IS NOT NULL", conn)

style = pd.DataFrame({
    "pa": pas.groupby("pitcher").size(), # # of pas
    "strikeouts": pas[pas["events"].isin(["strikeout", "strikeout_double_play"])].groupby("pitcher").size(), # # of strikeouts
    "batted_balls": bbs.groupby("pitcher").size(), 
    "ground_balls": bbs[bbs["bb_type"] == "ground_ball"].groupby("pitcher").size(), 
    "fly_balls": bbs[bbs["bb_type"].isin(["fly_ball", "popup"])].groupby("pitcher").size(),
}).fillna(0)

style["k_pct"] = style["strikeouts"] / style["pa"]
style["gb_pct"] = style["ground_balls"] / style["batted_balls"]
style["fb_pct"] = style["fly_balls"] / style["batted_balls"]

profiles = profiles.join(style[["pa", "batted_balls", "k_pct", "gb_pct", "fb_pct"]])

league_rates = {
    "k_pct": style["strikeouts"].sum() / style["pa"].sum(), 
    "gb_pct": style["ground_balls"].sum() / style["batted_balls"].sum(),
    "fb_pct": style["fly_balls"].sum() / style["batted_balls"].sum(),
}

noise_multiplier = 1
min_sample = {"starter": 80, "reliever": 50}

style_cols = {"strikeout": ("k_pct", "pa"), "ground_ball": ("gb_pct", "batted_balls"), "fly_ball": ("fb_pct", "batted_balls")}

style_cutoff_rows = []
for name, (rate, sample) in style_cols.items():
    p = league_rates[rate]
    profiles[rate + "_adj"] = profiles[rate] - noise_multiplier * (p * (1 - p) / profiles[sample]) ** 0.5 #uses standard error to give create noise adjusted rate column 
    profiles["style_" + name] = 0
    for r in ["starter", "reliever"]:
        in_pool = (profiles["role"] == r) & (profiles[sample] >= min_sample[r])
        cutoff = profiles[in_pool][rate + "_adj"].quantile(0.8)
        style_cutoff_rows.append({"role": r, "style": name, "cutoff": cutoff})
        profiles.loc[in_pool & (profiles[rate + "_adj"] >= cutoff), "style_" + name] = 1

pd.DataFrame(style_cutoff_rows).to_sql("style_cutoffs", conn, if_exists="replace", index=False)

profiles = profiles.reset_index() #turns pitcher_id from row name to just a regular column(numbers rows)

profiles.to_sql("pitcher_profiles", conn, if_exists="replace", index=False)
conn.close()

print(f"built pitcher_profiles: {len(profiles)} rows")

#EXPLANATIONS TO ADD LATER:

'''Leans on
A pitcher leans on a pitch when his usage of it is in the top 20% among pitchers in his role (starter or reliever) who throw it, as long as he has thrown at least 200 pitches.

Style
A pitcher has a style of strikeout, ground ball or fly ball when his rate is in the top 20% among pitchers in his role after a margin of error for sample size is subtracted, as long as he has at least 80 plate appearances or batted balls as a starter, or 50 as a reliever. Strikeout rate is per plate appearance, and ground ball and fly ball rates are per batted ball, with popups counted as fly balls.

Arm slot
A pitcher's arm slot comes from the median arm angle across his pitches, where 0° is sidearm and 90° is straight over the top: submarine is below -40°, sidearm is -40° to 18.25°, low three-quarters is 18.25° to 30.55°, three-quarters is 30.55° to 52.35°, and over the top is 52.35° and up, as long as he has at least 30 pitches with a recorded arm angle.'''