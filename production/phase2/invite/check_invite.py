#!/usr/bin/env python3
"""Verify a sealed game and private invitation using two isolated, network-mocked Chromium contexts."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright


class HostCard(HTMLParser):
    url = None

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.url = dict(attrs).get('href')


def run(args):
    card = HostCard()
    card.feed(args.card.read_text(encoding='utf-8'))
    if not card.url:
        raise ValueError('Missing host card anchor')
    address = urlsplit(card.url)
    token = address.fragment
    assert re.fullmatch(r't=[A-Za-z0-9_-]{43}', token)
    origin = address.scheme + '://' + address.netloc
    page_url = origin + address.path
    wrapper = (args.public / 'index.html').read_bytes()
    blobs = list(args.public.glob('game-*.bin'))
    assert len(blobs) == 1
    blob = blobs[0].read_bytes()
    assert token[2:].encode() not in wrapper and token[2:].encode() not in blob
    digest = hashlib.sha256(args.html.read_bytes()).hexdigest()
    version = json.loads((args.html.parent / 'manifest.json').read_text())['version']
    assert digest.encode() in wrapper
    code = 'TEST0123'
    joined = False
    latest = {}
    mistakes = []
    counters = {'cipher downloads':0, 'host seats':0, 'guest seats':0, 'tamper rejections':0}
    corrupt = False

    def respond(route):
        nonlocal joined
        request = route.request
        url = urlsplit(request.url)
        if token[2:] in request.url or token[2:] in str(request.headers) or token[2:] in str(request.post_data):
            mistakes.append('invitation sent in HTTP')
        if url.netloc == address.netloc:
            if url.path in (address.path, address.path + 'index.html'):
                route.fulfill(content_type='text/html; charset=utf-8', body=wrapper)
            elif url.path == address.path + blobs[0].name:
                counters['cipher downloads'] += 1
                body = blob[:-1] + bytes([blob[-1] ^ 1]) if corrupt else blob
                route.fulfill(content_type='application/octet-stream',body=body)
            else:
                route.fulfill(status=404)
            return
        if url.path.startswith('/api/rooms'):
            headers = {'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Methods':'POST,OPTIONS',
                       'Access-Control-Allow-Headers':'authorization,content-type','Content-Type':'application/json'}
            if request.method == 'OPTIONS':
                route.fulfill(status=204,headers=headers)
                return
            if url.path == '/api/rooms':
                counters['host seats'] += 1
                result = {'role':'host','room':code,'token':'local-test-host'}
            elif url.path == '/api/rooms/' + code + '/join':
                counters['guest seats'] += 1
                joined = True
                result = {'role':'guest','room':code,'token':'local-test-guest'}
            elif url.path.endswith('/sync'):
                role = 'guest' if request.headers.get('authorization','').endswith('guest') else 'host'
                other = 'host' if role == 'guest' else 'guest'
                data = request.post_data_json
                now = round(time.time()*1000)
                latest[role] = (data['seq'], data['data'], now)
                seq, payload, seen = latest.get(other,(0,None,0))
                result = {'peerJoined':joined,'serverTime':now,'peerSeen':seen,'peerSeq':seq,'peerData':payload}
            else:
                result = {'closed':True}
            route.fulfill(headers=headers,body=json.dumps(result))
            return
        # All other requests stay inside the test harness as well.
        route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium,headless=True,
            args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        def isolated():
            ctx = browser.new_context(service_workers='block')
            ctx.route('**/*',respond)
            ctx.grant_permissions(['clipboard-read','clipboard-write'],origin=origin)
            page = ctx.new_page()
            page.set_default_timeout(35000)
            return page
        host,guest = isolated(),isolated()
        # The fixture maps a nested HTTPS publishing path and both seats to local bytes.
        guest.goto(page_url)
        assert guest.get_by_label('试玩邀请链接').is_visible()
        assert counters['cipher downloads']==0 and guest.locator('#inline-game-config').count()==0
        corrupt = True
        guest.goto(card.url)
        guest.get_by_text('此邀请无法载入该版本。',exact=False).wait_for()
        assert guest.locator('#inline-game-config').count()==0
        counters['tamper rejections'] += 1
        corrupt = False
        host.goto(card.url)
        host.get_by_role('button',name='创建房间',exact=True).click()
        copy = host.get_by_role('button',name='复制邀请链接',exact=True)
        copy.click()
        invite = host.evaluate('navigator.clipboard.readText()')
        parts = urlsplit(invite)
        assert parts.scheme==address.scheme and parts.netloc==address.netloc and parts.path==address.path
        assert parts.fragment==token and parse_qs(parts.query).get('room')==[code]
        # Exercise the no-invite form with the actual guest link copied by the tested game.
        guest.goto(page_url)
        guest.get_by_label('试玩邀请链接').fill(invite)
        guest.get_by_role('button',name='进入试玩').click()
        guest.locator('.room-versus').wait_for()
        assert 'P2' in guest.locator('.room-versus').inner_text()
        # Direct opening the guest invitation also works in a fresh browsing session.
        direct = isolated()
        direct.goto(invite)
        direct.locator('.room-versus').wait_for()
        assert 'P2' in direct.locator('.room-versus').inner_text()
        for page in (host,guest,direct):
            value = page.locator('#inline-game-config').text_content()
            assert json.loads(value)['version']==version
            assert version in page.locator('footer').inner_text()
        assert counters['host seats']==1 and counters['guest seats']==2 and not mistakes
        browser.close()
    print('PASS: no-invite form, encrypted and integrity-checked game, corrupt payload rejected, real UI host-copy/guest-paste and direct guest URL.')
    print('Build:',version,'| Isolated browser contexts: 3 | Local room relay fixture; no external requests.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--html',required=True,type=Path)
    parser.add_argument('--card',required=True,type=Path)
    parser.add_argument('--public',required=True,type=Path)
    parser.add_argument('--chromium',default=os.environ.get('CHROMIUM_PATH'),required='CHROMIUM_PATH' not in os.environ)
    try:
        run(parser.parse_args())
    except Exception as exc:
        # Playwright's auto-wait errors can include the navigated private link.
        trace = exc.__traceback__
        location = 'unknown'
        while trace:
            frame=trace.tb_frame
            if frame.f_code.co_filename==__file__:
                location=str(trace.tb_lineno)
            trace=trace.tb_next
        sys.exit(f'Invite verification failed ({type(exc).__name__}) at test line {location}; private URLs withheld.')
