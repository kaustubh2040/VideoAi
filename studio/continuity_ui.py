"""Optional Cinematic Polish editor, without additional model/API calls."""
from __future__ import annotations

import json
from pathlib import Path

from . import continuity, continuity_preview, pipeline
from .config import OUTPUT


def render_cinematic_tab(cfg):
    import streamlit as st

    st.subheader('Cinematic Polish — scene transitions')
    st.caption('Each boundary uses the transition the story and the video\'s edit style picked (cut, dissolve, whip, push, flash, dip to black ...), each with its own small sound. '
               'This uses your existing images and voice; no new topics or AI requests.')
    items = [x for x in reversed(pipeline.queue()) if
             (OUTPUT / x['id'] / 'final_video.mp4').is_file() and
             x.get('status') in ('ready_for_review', 'failed_qa') and not x.get('youtube_id')]
    if not items:
        st.info('Generate one video first. Only unpublished videos awaiting review can be edited.')
        return
    title = {x['id']: x.get('title','') for x in items}
    vid = st.selectbox('Unpublished video', list(title),
                       format_func=lambda x: f'{title[x]} · {x}', key='polish_video')
    folder = OUTPUT / vid
    scenes_p = json.loads((folder/'plan.json').read_text(encoding='utf-8'))['scenes']
    if len(scenes_p) < 2:
        st.info('This video has only one scene and does not need scene transitions.')
        return
    scenes = [{'kind': 'image', 'src': folder/'images'/f'scene_{i:02d}.png',
               'delivery': sc.get('delivery', '')} for i, sc in enumerate(scenes_p, 1)]
    try:
        edit = continuity.get_or_create(folder, scenes)
    except Exception as error:
        st.error(f'Unable to load transition settings: {error}')
        return
    n_cuts = sum(x['style']=='cut' for x in edit['boundaries'])
    st.write(f'**{len(edit["boundaries"])} boundaries:** {n_cuts} clean cuts and '
             f'{len(edit["boundaries"])-n_cuts} short dissolves. '
             'The existing video is not modified until you click Apply.')
    st.info('For a cinematic historical documentary, clean cuts usually look better than '
            'crossfading unrelated soldiers, forts or faces. Use dissolves sparingly.')
    index = st.selectbox('Transition to inspect', list(range(1,len(scenes_p))),
                         format_func=lambda i:f'Scene {i} → Scene {i+1}', key='polish_boundary')
    current = edit['boundaries'][index-1]
    col1, col2 = st.columns(2)
    for col, number in ((col1, index), (col2, index+1)):
        with col:
            photo = folder/'images'/f'scene_{number:02d}.png'
            if photo.is_file():
                st.image(str(photo), caption=f'Scene {number}', width=190)
            else:
                st.caption(f'Scene {number}: stock/video')
            st.caption(str(scenes_p[number-1].get('narration',''))[:140])
    options = list(continuity.ALL_STYLES)
    labels = {'cut': 'Clean cut (recommended for action)', 'dissolve': 'Short soft dissolve',
              'blur_dissolve': 'Blur dissolve (dreamy)', 'whip_left': 'Whip pan left (fast, whoosh)',
              'whip_right': 'Whip pan right (fast, whoosh)', 'push_left': 'Push left (journey)',
              'push_up': 'Push up', 'smooth_left': 'Smooth wipe', 'zoom_through': 'Zoom through',
              'flash': 'White flash (lightning, reveal)', 'dip_black': 'Dip to black (time passes)',
              'light_leak': 'Warm light leak'}
    style = st.selectbox('Edit', options, index=options.index(current['style']),
                         format_func=lambda v: labels.get(v, v),
                         key=f'polish_style_{vid}_{index}')
    if style == 'dissolve':
        duration = st.slider('Dissolve duration (seconds)', 0.08, 0.35,
                             float(min(0.35, max(0.08, current['duration'] or 0.20))), step=0.01,
                             key=f'polish_duration_{vid}_{index}')
    elif style != 'cut':
        duration = st.slider('Transition duration (seconds)', 0.15, 0.60,
                             float(min(0.60, max(0.15, current['duration'] or 0.30))), step=0.01,
                             key=f'polish_duration_{vid}_{index}')
    else:
        duration = 0.0
    st.caption('Current rationale: '+current.get('reason',''))
    a,b,c = st.columns(3)
    if a.button('Save this edit', key=f'save_polish_{vid}_{index}'):
        edit['boundaries'][index-1] = {'after_scene':index, 'style':style,
                                      'duration':duration,
                                      'reason':'Manual editor choice'}
        continuity.save(folder,edit)
        st.success('Saved. Apply all saved edits when ready.')
    if b.button('Preview choice', key=f'preview_polish_{vid}_{index}'):
        try:
            with st.spinner('Making a small local transition preview...'):
                result=continuity_preview.preview(folder,index,style,duration)
            st.video(str(result))
        except Exception as error:
            st.error(f'Preview unavailable: {error}')
    if c.button('Reset all to automatic', key=f'reset_polish_{vid}'):
        continuity.save(folder, continuity.new_plan(scenes))
        st.success('Reset to the conservative local edit plan.')
        st.rerun()
    st.caption('Preview shows the intended cut/dissolve using simple camera moves at reduced '
               'resolution. The full video keeps its original Living Motion effects and captions.')
    st.divider()
    if st.button('Apply saved cinematic edits to SAME video', type='primary',
                 key=f'apply_polish_{vid}', use_container_width=True):
        try:
            with st.spinner('Re-rendering locally from cached images and narration...'):
                result=pipeline.rerender_cinematic(cfg,vid)
            st.success('Cinematic render passed mandatory QA. Watch it before approval.')
            st.video(str(result['video']))
        except Exception as error:
            st.error(f'Polish failed; previous video was restored: {error}')
    baseline=folder/'video_before_cinematic_polish.mp4'
    if baseline.is_file():
        st.caption('The first pre-polish version is saved in case you dislike the edited result.')
        if st.button('Restore pre-polish video', key=f'restore_polish_{vid}'):
            try:
                pipeline.restore_pre_cinematic(vid)
                st.success('The video and review metadata were restored.')
                st.rerun()
            except Exception as error:
                st.error(str(error))
    st.warning('Before YouTube approval, watch the full result and check story accuracy, '
               'captions, sound and the transitions. An automated edit cannot guarantee monetization.')
