"""Eight fictional merchant layouts. All ledger amounts are integer paise.

For a cash-rounded sale the adjusted cash line is the target. A distinct
settlement Balance does not supersede an invoice Total. Missing pages have
no printed invoice amount even when some components can be added.
"""
from functools import lru_cache
from pathlib import Path
import io
import random

import numpy as np
from PIL import Image, ImageFont, ImageDraw, ImageFilter

SEED = 91827643
# Store, city, goods, font, invoice label, paper width, text size, line height
shops = [
    ('River Bakery','Jaipur',('Bread','Muffin','Tart'),'Georgia','Grand Total',746,28,51),
    ('Peak Outdoor','Shimla',('Flask','Torch','Cap'),'Tahoma','Invoice amount',692,27,48),
    ('Park Paper','Surat',('Journal','Pens','Tape'),'Courier New','Total due',781,28,42),
    ('Indigo Tea','Bhopal',('Tea tin','Infuser','Mug'),'Arial Narrow','Net payable',615,29,46),
    ('Hill Optics','Panaji',('Glasses','Cloth','Case'),'Arial','Amount due',735,28,51),
    ('Lotus Decor','Kolkata',('Cushion','Tray','Mat'),'Verdana','Amount payable',846,28,47),
    ('City Sports','Patna',('Bat','Ball','Grip'),'Times New Roman','Bill total',657,26,45),
    ('Sand Prints','Kochi',('Poster','Frame','Print'),'Trebuchet MS','Invoice total',788,29,50),
]
modes = ['cash_round','faded_round','near_tender','dual_cash','duplicate_summary',
         'balance','card_settlement','gift_cash','missing','missing_tax','zero','refund']

def money(v):
    return ('-' if v < 0 else '') + f'{abs(v)//100:,}.{abs(v)%100:02}'


@lru_cache(maxsize=200)
def face(name, bold, size):
    path = Path('/System/Library/Fonts/Supplemental') / (name + (' Bold' if bold else '') + '.ttf')
    return ImageFont.truetype(str(path), size)


def pages(seed=SEED):
    rng = random.Random(seed)
    for i, (shop, city, goods, font, due, w, fs, dy) in enumerate(shops):
        for j, mode in enumerate(modes):
            missing = mode.startswith('missing')
            rounded = mode in ('cash_round', 'faded_round')
            faded = mode == 'faded_round' or (mode in ('gift_cash', 'balance', 'near_tender') and i % 2 == 0)
            sign = -1 if mode == 'refund' else 1
            rate = [9, 6, 6, 9, 6, 9, 9, 6][i]
            while True:
                items = [rng.randrange(4300, 146700), rng.randrange(1350, 33000), rng.randrange(800, 12900)]
                subtotal = sum(items)
                discount = (subtotal if mode == 'zero' else subtotal // 8 if
                            (mode in ('near_tender', 'card_settlement', 'gift_cash', 'duplicate_summary') and ((i+j)%2 or mode=='gift_cash')) else 0)
                fee = 100 * rng.randint(6, 32) if (i+j)%3 == 0 and mode != 'zero' else 0
                base = subtotal - discount + fee
                half = (base * rate + 50) // 100
                tax = half * 2
                before = base + tax
                difference = (before + 50) // 100 * 100 - before
                # Both signs in every layout, excluding ties and tiny deltas.
                if not (rounded or mode == 'balance') or (3 <= abs(difference) <= 49 and (difference > 0) == bool((i+j)%2)):
                    break
            adjustment = difference if rounded else 0
            total = sign * (before + adjustment)
            ledger = dict(items=items, discount=discount, fee=fee, tax=tax, rounding=adjustment, sign=sign, printed=[])
            payment = ledger['printed']
            if not missing:
                bill_label = 'Credit total' if sign < 0 else due
                if rounded:
                    bill_label = ('Cash Paid', 'Cash Applied', 'Paid in cash', 'CASH PAID')[i % 4]
                if mode == 'balance':
                    bill_label = 'Total'
                payment.append((bill_label, total))
                if mode == 'balance':
                    payment.extend([('Settlement rounding', difference), ('Balance', total + difference)])
                elif mode == 'near_tender':
                    extra = [8, 13, 19, 22, 27, 34, 41, 49][i]
                    payment.extend([('Cash tendered', total + extra), ('Change due', extra)])
                elif mode == 'dual_cash':
                    left = (total // 20000 + 1) * 10000
                    right = left if i % 4 != 3 else left + 5000
                    payment.extend([('Cash tendered', left), ('Cash tendered', right), ('Change due', left + right - total)])
                elif mode == 'duplicate_summary':
                    gross = (total // 10000 + 1) * 10000
                    payment.extend([('Cash tendered', gross), ('Change due', gross - total), ('Cash summary', gross)])
                elif mode=='card_settlement':
                    payment.extend([(('VISA (Completed)' if i%2 else 'Card payment'),-total),('Balance',0)])
                elif mode=='gift_cash':
                    part = total * rng.randrange(23, 62) // 100
                    lines = [('Gift card', part), ('Cash paid', total-part)]
                    payment.extend(lines if i % 3 != 1 else reversed(lines))
                    if i%2:payment.append(('Coupon savings',discount))
            m = [48,27,57,35,39,24,31,42][i]
            bg, ink = (232, 107) if faded else (251 - i, 14 + 3*i)
            im = Image.new('L', (w, dy * 45), bg)
            draw = ImageDraw.Draw(im)
            y = dy
            def row(k, v='', bold=False, scale=1, center=False, band=False, indent=0):
                nonlocal y
                ft = face(font, bold, int(fs * scale))
                assert draw.textlength(k, font=ft) + draw.textlength(v, font=ft) + 12 < w - 2*m - indent, (k, v, i)
                if band:
                    draw.rectangle((m-6, y-dy*.46, w-m+6, y+dy*.46), fill=ink)
                color = bg if band else ink
                draw.text((w//2 if center else m+indent, y), k, font=ft, anchor='mm' if center else 'lm', fill=color)
                if v:
                    draw.text((w-m, y), v, font=ft, anchor='rm', fill=color)
                y += dy
            def rule():
                nonlocal y
                for x in range(m, w-m, 18):
                    draw.line((x, y, min(w-m, x+[10, 18, 5, 18][i%4]), y), fill=ink, width=1+i%3)
                if i in (0, 3):
                    draw.line((m, y+5, w-m, y+5), fill=ink)
                y += round(dy * .73)
            kind = 'Credit note' if sign < 0 else 'Tax invoice'
            stamp = f'{rng.randint(1,22):02} Dec 2026'
            invoice = f'{chr(65+i)}-{rng.randint(11011,99889)}'
            if i in (1, 4, 5):
                row(shop, bold=True, scale=1.18, center=True, band=i==3)
                row(city + '    /    ' + kind, scale=.83, center=True)
                row('Doc ' + invoice, stamp, scale=.8)
            elif i in (2, 6, 7):
                row(shop, city, True, 1.13)
                row(kind + ' ' + invoice, stamp, scale=.79)
                row('Customer copy', 'Till 0'+str(i+1), scale=.75)
            else:
                row(kind.upper(), invoice, True, .83, band=True)
                row(shop, bold=True, scale=1.2)
                row(city, stamp, scale=.87)
            rule()
            row('Counter', str(i+2), scale=.76)
            row('Item     /     Qty' if i%2==0 else 'Description', 'Value (INR)', True, .79, band=i in (1, 6))
            for num, (product, price) in enumerate(zip(goods, items)):
                desc = f'{product}    x1' if i%2==0 else f'{num+1}.  {product}'
                row(desc, money(price * sign), scale=.94)
            rule()
            inset = (w//6) if i in (0, 4, 6) else 0
            row('Subtotal', money(subtotal * sign), indent=inset)
            if discount:
                row('Coupon discount', money(-discount), indent=inset)
            if fee:
                row('Packing fee', money(fee * sign), indent=inset)
            row(f'CGST {rate}%', money(half * sign), scale=.93, indent=inset)
            row(f'SGST {rate}%', money(half * sign), scale=.93, indent=inset)
            if rounded:
                row('Total', money(before), True, indent=inset)
                text = money(adjustment)
                if i%4!=2 and adjustment < 0:
                    text = text[1:] + '-'
                if i%2==0 and adjustment > 0:
                    text = '+' + text
                row(('Round off', 'Cash rounding', 'Rounding adjustment')[i%3], text, scale=.93, indent=inset)
            if i in (0,2,4,7):
                rule()
            if missing:
                row('Awaiting settlement' if i%2 else 'Not settled', scale=.83)
            for n, (label, value) in enumerate(payment):
                if n==1 and mode not in ('balance',) and i in (1,4,6):
                    row('PAYMENT DETAILS', bold=True, scale=.78, center=True)
                if label == 'Cash summary':
                    rule()
                row(label, money(value), n==0, 1.07 if n==0 else .94, band=(n==0 and i in (2,5,7)) or (label=='Balance' and i in (1,3)))
            rule()
            if mode in ('missing_tax', 'balance') or (mode!='missing' and i in (1,3,6)):
                row('GST BREAKDOWN', bold=True, scale=.77, center=i%2==0)
                row('Taxable value', money(base * sign), scale=.81)
                row('GST Total' if i%2 else 'Total GST', money(tax * sign), True, .83)
            if i in (2, 4, 5, 7):
                row('Line items', '3', scale=.73)
            row('Fictional receipt   /   INR', scale=.72, center=True)
            if i in (0,2,5,7):
                draw.rectangle((9, 9, w-10, y), outline=ink, width=2)
            assert y < im.height - dy
            im = im.crop((0,0,w,y+dy//2))
            if faded:
                im = im.filter(ImageFilter.GaussianBlur(fs * .043))
                noise = np.random.default_rng(seed + 100*i+j).normal(0, 5, size=(im.height,im.width))
                im = Image.fromarray(np.clip(np.asarray(im)+noise,0,255).astype('uint8'))
            im = im.rotate(rng.uniform(-1.65, 1.65), Image.Resampling.BICUBIC, expand=True, fillcolor=bg)
            output = io.BytesIO()
            im.save(output, 'PNG')
            yield output.getvalue(), dict(id=f'INK-{i+1:02}-{j+1:02}', source=shop, dataset='india', condition=mode,
                                          label=None if missing else money(total), ledger=ledger)
