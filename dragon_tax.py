"""Dragon Tax — a limited resident senior-citizen tax estimator.
FY 2025-26 / AY 2026-27. Run: streamlit run dragon_tax.py
Run calculation checks without Streamlit: python dragon_tax.py --self-test
"""
import math
import sys
from decimal import Decimal, ROUND_HALF_UP

FY = '2025–26'
AY = '2026–27'
LTCG_LIMIT = 125_000


def rupees(value):
    """Format using Indian digit grouping (e.g. ₹12,50,000.00)."""
    amount = Decimal(str(value)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    whole, fraction = f'{abs(amount):.2f}'.split('.')
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while head:
            groups.insert(0, head[-2:])
            head = head[:-2]
        whole = ','.join(groups + [tail])
    return f'{"−" if amount < 0 else ""}₹{whole}.{fraction}'


def round_to_ten(amount):
    """Ignore paise, then round to nearest ₹10 (sections 288A / 288B)."""
    amount = round(float(amount), 2)
    rounded = ((int(abs(amount)) + 5) // 10) * 10
    return -rounded if amount < 0 else rounded


def classify_itr(stcg=0, ltcg_112a=0, other_ltcg=0, capital_loss=False):
    if stcg > 0 or ltcg_112a > LTCG_LIMIT or other_ltcg > 0 or capital_loss:
        return 'ITR-2'
    return 'ITR-1'


def calculate_tax(*, age, regime, pension=0, family_pension=0,
                  fd_interest=0, scss_interest=0, savings_interest=0,
                  other_deposit_interest=0, dividend_income=0, other_income=0,
                  stcg=0, ltcg_112a=0, other_ltcg=0, capital_loss=False,
                  eligible_80c=0, eligible_80d=0, tds=0, advance_tax=0):
    """Core machinery from the nine Jupyter blocks; no Streamlit dependency."""
    regime = regime.strip().lower()
    if age < 60 or regime not in ('old', 'new'):
        raise ValueError('Select a senior citizen aged 60 or above and a valid tax regime.')
    amounts = (pension, family_pension, fd_interest, scss_interest, savings_interest,
               other_deposit_interest, dividend_income, other_income, stcg, ltcg_112a,
               other_ltcg, eligible_80c, eligible_80d, tds, advance_tax)
    if any(not math.isfinite(v) or v < 0 for v in amounts):
        raise ValueError('All monetary inputs must be finite and non-negative.')

    # Blocks 4 and 5 — Gross income by head
    income_salary = pension
    total_deposit_interest = fd_interest + scss_interest + savings_interest + other_deposit_interest
    income_other_sources = family_pension + total_deposit_interest + dividend_income + other_income

    # Block 6 — Capital gains / provisional ITR classification
    itr = classify_itr(stcg, ltcg_112a, other_ltcg, capital_loss)
    if itr == 'ITR-2':
        raise ValueError('Capital gains or losses require a detailed ITR-2 computation (assuming no business or professional income).')
    total_capital_gains = stcg + ltcg_112a + other_ltcg

    # Block 7 — Deductions under income heads first, then Chapter VI-A
    if regime == 'old':
        standard_deduction = min(pension, 50_000)
        family_pension_deduction = min(family_pension / 3, 15_000)
    else:
        standard_deduction = min(pension, 75_000)
        family_pension_deduction = min(family_pension / 3, 25_000)

    net_salary = income_salary - standard_deduction
    net_ifos = income_other_sources - family_pension_deduction
    gross_regular_income = net_salary + net_ifos

    # Cap the combined deductions at regular income, excluding Section 112A LTCG.
    deduction_80c = deduction_80d = deduction_80ttb = 0.0
    if regime == 'old':
        deduction_80ttb = min(total_deposit_interest, 50_000, gross_regular_income)
        deduction_80c = min(eligible_80c, 150_000, max(0, gross_regular_income - deduction_80ttb))
        deduction_80d = min(eligible_80d, 50_000, max(0, gross_regular_income - deduction_80ttb - deduction_80c))
    chapter_via = deduction_80c + deduction_80d + deduction_80ttb
    taxable_regular_income = max(0, gross_regular_income - chapter_via)

    # Block 8 — Slab taxes, rebate, marginal relief and cess
    total_income = round_to_ten(taxable_regular_income + total_capital_gains)
    if total_income > 5_000_000:
        raise ValueError('Total income exceeds ₹50 lakh. A full computation including surcharge is required.')
    slab_income = max(0, total_income - ltcg_112a)
    if regime == 'old':
        if age >= 80:
            slabs = [(0, 500_000, 0), (500_000, 1_000_000, .20), (1_000_000, float('inf'), .30)]
        else:
            slabs = [(0, 300_000, 0), (300_000, 500_000, .05),
                     (500_000, 1_000_000, .20), (1_000_000, float('inf'), .30)]
    else:
        slabs = [(0, 400_000, 0), (400_000, 800_000, .05),
                 (800_000, 1_200_000, .10), (1_200_000, 1_600_000, .15),
                 (1_600_000, 2_000_000, .20), (2_000_000, 2_400_000, .25),
                 (2_400_000, float('inf'), .30)]
    income_tax = sum(max(0, min(slab_income, upper) - lower) * rate
                     for lower, upper, rate in slabs)
    rebate = marginal_relief = 0.0
    if regime == 'old' and total_income <= 500_000:
        rebate = min(income_tax, 12_500)
    elif regime == 'new':
        if total_income <= 1_200_000:
            rebate = min(income_tax, 60_000)
        else:
            marginal_relief = max(0, income_tax - (total_income - 1_200_000))
    tax_after_rebate = max(0, income_tax - rebate - marginal_relief)
    cess = tax_after_rebate * .04
    total_tax = tax_after_rebate + cess

    # Block 9 — TDS and advance tax, rounded final balance
    total_taxes_paid = tds + advance_tax
    net_tax = total_tax - total_taxes_paid
    rounded_net_tax = round_to_ten(net_tax)

    return {
        'itr': itr, 'category': 'Super Senior Citizen' if age >= 80 else 'Senior Citizen',
        'income_salary': income_salary, 'income_other_sources': income_other_sources,
        'total_deposit_interest': total_deposit_interest, 'total_capital_gains': total_capital_gains,
        'standard_deduction': standard_deduction, 'family_pension_deduction': family_pension_deduction,
        'net_salary': net_salary, 'net_ifos': net_ifos,
        'gross_total_income': gross_regular_income + total_capital_gains,
        'deduction_80c': deduction_80c, 'deduction_80d': deduction_80d,
        'deduction_80ttb': deduction_80ttb, 'chapter_via': chapter_via,
        'taxable_regular_income': taxable_regular_income, 'total_income': total_income,
        'income_tax': income_tax, 'rebate': rebate, 'marginal_relief': marginal_relief,
        'tax_after_rebate': tax_after_rebate, 'cess': cess, 'total_tax': total_tax,
        'tds': tds, 'advance_tax': advance_tax, 'total_taxes_paid': total_taxes_paid,
        'net_tax': rounded_net_tax,
    }


def main():
    import streamlit as st

    st.set_page_config(page_title='Dragon Tax | Senior Citizens', page_icon='🐉', layout='centered')
    st.markdown('''<style>
    .block-container {max-width: 790px; padding-top: 2.5rem; padding-bottom: 3rem;}
    [data-testid="stMarkdownContainer"] p, [data-testid="stWidgetLabel"] p {
        font-size: 1.08rem; line-height: 1.55;
    }
    [data-testid="stNumberInput"] input, [data-testid="stTextInput"] input {
        font-size: 1.12rem; min-height: 46px;
    }
    [data-testid="stButton"] button {min-height: 52px; font-size: 1.1rem; font-weight: 600;}
    [data-testid="stMetricValue"] {font-size: 1.8rem;}
    </style>''', unsafe_allow_html=True)

    # Block 1 — Welcome
    st.title('🐉 Dragon Tax')
    st.subheader('Income tax calculator for senior citizens')
    st.caption(f'Financial Year {FY}  ·  Assessment Year {AY}')
    st.write('Enter your income and tax details to estimate your tax payable or refund.')
    name = st.text_input('Your first name (optional)', placeholder='Enter your first name')
    age = st.number_input('Age at the end of the financial year', min_value=0, max_value=120, value=60, step=1)
    regime = st.radio('Select your tax regime', ['Old', 'New'], index=None, horizontal=True)
    resident = st.radio('Were you resident and ordinarily resident in India for this financial year?', ['Yes', 'No / Not sure'], index=None, horizontal=True)

    # Block 2 — Eligibility
    if age < 60:
        st.warning('Dragon Tax is designed for senior citizens aged 60 or above.')
        st.stop()
    if resident == 'No / Not sure':
        st.warning('This version is designed for resident Indian senior citizens. Please confirm your residential status before calculating.')
        st.stop()
    if regime is None or resident is None:
        st.info('Select your tax regime and residential status to continue.')
        st.stop()
    category = 'Super Senior Citizen' if age >= 80 else 'Senior Citizen'
    st.success(f'Welcome{", " + name.strip() if name.strip() else ""}! {category} · {regime} tax regime')
    if age >= 75:
        st.info('A filing exemption under Section 194P may apply to certain resident taxpayers aged 75 or older. Confirm all conditions with your specified pension-paying bank.')

    # Block 3 — Documents
    st.divider()
    st.header('1. Keep your documents ready')
    form16 = st.radio('Do you have your Form 16?', ['Yes', 'No'], index=None, horizontal=True)
    if form16 == 'Yes':
        st.write('Keep your Form 16 and pension statements handy.')
    elif form16 == 'No':
        st.write('Refer to your pension statements and Annual Information Statement (AIS).')
    with st.expander('How to download your AIS', expanded=form16 == 'No'):
        st.markdown('''1. Visit the [Income Tax e-filing portal](https://www.incometax.gov.in/).
2. Log in to your account.
3. Select **Annual Information Statement (AIS)**, or go to **e-File → Income Tax Return → View AIS**.
4. Click **Proceed**, select the AIS tile and financial year 2025–26.
5. Download the statement as a PDF.

Also keep your bank and post office interest certificates and tax challans ready.''')
    ais = st.radio('Do you have your AIS ready?', ['Yes', 'No'], index=None, horizontal=True)
    if ais == 'No':
        st.caption('You can continue with your pension and interest records, but verify your AIS before filing.')
    st.caption('Please do not enter PAN, Aadhaar, bank account numbers or upload private tax documents.')

    def money(label, help_text=None, key=None):
        return st.number_input(label, min_value=0.0, value=0.0, step=1000.0,
                               format='%.2f', help=help_text, key=key)

    # Block 4 — Pension
    st.divider()
    st.header('2. Pension income')
    st.caption('Enter annual amounts in rupees, before TDS. Leave zero if not applicable.')
    pension = money('Your own regular pension (₹)', 'Gross annual taxable regular pension, before standard deduction. Exclude exempt commuted pension.', key='pension')
    family_pension = money('Family pension (₹)', 'Taxable pension received after an eligible family member’s death. This is Income from Other Sources.', key='family_pension')
    st.caption('Example: ₹30,000 per month = ₹3,60,000 annually.')

    # Block 5 — IFOS
    st.divider()
    st.header('3. Interest and other income')
    st.caption('Enter interest earned, not deposit principal. Do not deduct TDS from these amounts.')
    fd_interest = money('Bank FD interest (₹)', key='fd')
    scss_interest = money('SCSS interest (₹)', key='scss')
    savings_interest = money('Savings account interest (₹)', key='savings')
    other_deposit_interest = money('Other eligible bank / post office deposit interest (₹)', 'Do not repeat interest already entered above. Enter only eligible deposit interest here.', key='other_deposit')
    dividend_income = money('Dividend income (₹)', key='dividends')
    other_income = money('Other regular taxable income (₹)', 'Exclude family pension, capital gains, rent, business income and special-rate income.', key='other_income')
    total_deposit_interest = fd_interest + scss_interest + savings_interest + other_deposit_interest
    income_other_sources = family_pension + total_deposit_interest + dividend_income + other_income
    st.write(f'**Gross income from other sources:** {rupees(income_other_sources)}')

    # Block 6 — Capital gains and ITR guidance
    st.divider()
    st.header('4. Capital gains')
    cap_choice = st.radio('Did you have any capital gains or losses?', ['No', 'Yes', 'Not sure'], index=None, horizontal=True)
    stcg = ltcg_112a = other_ltcg = 0.0
    capital_loss = False
    if cap_choice == 'Yes':
        st.caption('Enter actual gains, not gross sale proceeds. Refer to your capital gains statement.')
        stcg = money('Short-term capital gains (₹)', key='stcg')
        ltcg_112a = money('Eligible long-term equity gains under Section 112A (₹)', 'Enter the eligible calculated gain before the ₹1,25,000 threshold.', key='ltcg112a')
        other_ltcg = money('Other long-term capital gains (₹)', key='other_ltcg')
        capital_loss = st.checkbox('I have capital losses or brought-forward capital losses.')
        if ltcg_112a > 100_000 and ltcg_112a <= LTCG_LIMIT and not (stcg or other_ltcg or capital_loss):
            st.info('Equity gains exceed ₹1 lakh. Review your capital gains statement. Eligible Section 112A gains up to ₹1.25 lakh may still qualify for ITR-1.')
    itr = classify_itr(stcg, ltcg_112a, other_ltcg, capital_loss)
    if cap_choice == 'Not sure':
        st.warning('Check your broker’s capital gains statement and AIS before calculating.')
    elif itr == 'ITR-2':
        st.warning('ITR-2 is generally required for these gains or losses, assuming no business/professional income. Dragon Tax does not estimate this more complex tax.')
    elif cap_choice in ('Yes', 'No'):
        st.info('You may qualify for ITR-1 based on your capital gains details, subject to other eligibility rules.')

    # Block 7 — Deductions
    st.divider()
    st.header('5. Deductions')
    eligible_80c = eligible_80d = 0.0
    if regime == 'Old':
        st.caption('Enter only amounts that are eligible for deduction.')
        eligible_80c = money('Eligible investments / payments under Section 80C (₹)', 'Combined 80C limit used by this calculator: ₹1,50,000. Include qualifying SCSS investment, not its interest.', key='80c')
        eligible_80d = money('Eligible self/family deduction under Section 80D (₹)', 'Eligible health insurance, preventive check-ups and qualifying medical expenses for uninsured seniors. Limit ₹50,000; separate parental deduction is outside scope.', key='80d')
        st.write(f'**Potential Section 80TTB deduction:** {rupees(min(total_deposit_interest, 50_000))}')
        st.caption('The standard pension deduction up to ₹50,000 and family pension deduction up to ₹15,000 are calculated automatically.')
    else:
        st.info('Standard pension deduction up to ₹75,000 and family pension deduction up to ₹25,000 are calculated automatically. Sections 80C, 80D and 80TTB are not applied under the new regime.')

    # Block 9 — Collect taxes paid before showing final computation
    st.divider()
    st.header('6. Tax already paid')
    st.caption('Refer to your tax credit records and challans. Enter only credit for this financial year.')
    tds = money('Total TDS deducted (₹)', key='tds')
    advance_tax = money('Advance tax paid (₹)', key='advance_tax')
    st.caption('This version does not account for TCS, self-assessment tax already paid, late filing fees or interest.')

    outside_scope = st.checkbox('I have income or tax circumstances outside this calculator.', help='Examples: business or property income, foreign income/assets, unlisted shares, company directorship, other losses or deductions, TCS, self-assessment tax, TDS under section 194N or other special-rate income.')
    st.divider()

    # Blocks 8 & 9 — Compute and display results
    if st.button('Calculate my tax', type='primary', use_container_width=True):
        if outside_scope:
            st.warning('Your return needs a more detailed computation. Dragon Tax will not show a potentially incomplete estimate.')
        elif cap_choice is None or cap_choice == 'Not sure':
            st.warning('Please confirm your capital gains details first.')
        else:
            try:
                result = calculate_tax(age=age, regime=regime, pension=pension,
                    family_pension=family_pension, fd_interest=fd_interest, scss_interest=scss_interest,
                    savings_interest=savings_interest, other_deposit_interest=other_deposit_interest,
                    dividend_income=dividend_income, other_income=other_income, stcg=stcg,
                    ltcg_112a=ltcg_112a, other_ltcg=other_ltcg, capital_loss=capital_loss,
                    eligible_80c=eligible_80c, eligible_80d=eligible_80d, tds=tds, advance_tax=advance_tax)
            except ValueError as error:
                st.warning(str(error))
            else:
                st.header('Your estimated tax summary')
                st.caption(f'{category} · {regime} regime · FY {FY}')
                balance = result['net_tax']
                if balance > 0:
                    st.error(f'Estimated tax payable: {rupees(balance)}')
                elif balance < 0:
                    st.success(f'Estimated tax refund: {rupees(-balance)}')
                else:
                    st.success('No outstanding tax liability.')
                c1, c2 = st.columns(2)
                c1.metric('Total tax liability', rupees(result['total_tax']))
                c2.metric('Tax already paid', rupees(result['total_taxes_paid']))

                rows = [
                    ('Gross pension (salaries)', 'income_salary'),
                    ('Less: standard deduction', 'standard_deduction'),
                    ('Net income from salaries', 'net_salary'),
                    ('Gross income from other sources', 'income_other_sources'),
                    ('Less: family pension deduction', 'family_pension_deduction'),
                    ('Net income from other sources', 'net_ifos'),
                    ('Eligible Section 112A LTCG', 'total_capital_gains'),
                    ('Gross total income', 'gross_total_income'),
                    ('Section 80C deduction', 'deduction_80c'),
                    ('Section 80D deduction', 'deduction_80d'),
                    ('Section 80TTB deduction', 'deduction_80ttb'),
                    ('Total Chapter VI-A deductions', 'chapter_via'),
                    ('Total taxable income (rounded)', 'total_income'),
                    ('Income tax before rebate', 'income_tax'),
                    ('Less: Section 87A rebate', 'rebate'),
                    ('Less: marginal relief', 'marginal_relief'),
                    ('Tax after rebate / relief', 'tax_after_rebate'),
                    ('Health and education cess (4%)', 'cess'),
                    ('Total tax liability', 'total_tax'),
                    ('Less: TDS', 'tds'),
                    ('Less: advance tax', 'advance_tax'),
                ]
                st.table([{'Particulars': label, 'Amount': rupees(result[key])} for label, key in rows])
                st.info('ITR-1 may be suitable based on the details entered. Check the official eligibility conditions, including residential status, directorship, unlisted equity, foreign assets and losses, before filing.')
                st.caption('Indicative calculation only. This is not an ITR filing or a final assessment of your tax liability.')

    with st.expander('Official references and scope'):
        st.markdown('''- [Senior citizens: AY 2026–27 rates and deductions](https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-2)
- [ITR-1 eligibility FAQ](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/ITR1-FAQ)
- [ITR-2 eligibility FAQ](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/itr-2/itr-2-faqs)
- [AIS download help](https://www.incometax.gov.in/iec/foportal/ais-faq)

The calculator covers common resident senior-citizen income and deductions for FY 2025–26 only. It does not save entries in a database or request identity documents. A hosted Streamlit app processes entered data on its server.''')


def run_self_tests():
    """Calculation checks that work without importing Streamlit."""
    import unittest

    class Tests(unittest.TestCase):
        def test_old_rebate(self):
            self.assertAlmostEqual(calculate_tax(age=65, regime='old', other_income=500_000)['total_tax'], 0)
        def test_senior_old_slabs(self):
            self.assertAlmostEqual(calculate_tax(age=65, regime='old', other_income=600_000)['total_tax'], 31_200)
        def test_super_senior_old_slabs(self):
            self.assertAlmostEqual(calculate_tax(age=82, regime='old', other_income=600_000)['total_tax'], 20_800)
        def test_new_rebate_boundary(self):
            self.assertAlmostEqual(calculate_tax(age=65, regime='new', other_income=1_200_000)['total_tax'], 0)
        def test_new_marginal_relief(self):
            self.assertAlmostEqual(calculate_tax(age=65, regime='new', other_income=1_210_000)['total_tax'], 10_400)
        def test_new_slabs(self):
            self.assertAlmostEqual(calculate_tax(age=65, regime='new', other_income=1_500_000)['total_tax'], 109_200)
        def test_pension_and_ifos_deductions(self):
            r = calculate_tax(age=65, regime='old', pension=600_000, family_pension=90_000, fd_interest=35_000, scss_interest=40_000)
            self.assertEqual(r['income_salary'], 600_000)
            self.assertEqual(r['income_other_sources'], 165_000)
            self.assertEqual(r['standard_deduction'], 50_000)
            self.assertEqual(r['family_pension_deduction'], 15_000)
            self.assertEqual(r['deduction_80ttb'], 50_000)
        def test_new_deductions(self):
            r = calculate_tax(age=65, regime='new', pension=650_000, family_pension=90_000, fd_interest=50_000, eligible_80c=150_000)
            self.assertEqual(r['standard_deduction'], 75_000)
            self.assertEqual(r['family_pension_deduction'], 25_000)
            self.assertEqual(r['chapter_via'], 0)
        def test_112a(self):
            r = calculate_tax(age=65, regime='new', other_income=1_075_000, ltcg_112a=125_000)
            self.assertEqual(r['total_income'], 1_200_000)
            self.assertEqual(r['total_tax'], 0)
        def test_112a_counts_for_rebate(self):
            r = calculate_tax(age=65, regime='old', other_income=490_000, ltcg_112a=20_000)
            self.assertEqual(r['rebate'], 0)
            self.assertAlmostEqual(r['total_tax'], 9_880)
        def test_itr2_referral(self):
            self.assertEqual(classify_itr(stcg=1), 'ITR-2')
            self.assertEqual(classify_itr(ltcg_112a=125_000), 'ITR-1')
            self.assertEqual(classify_itr(ltcg_112a=125_001), 'ITR-2')
            self.assertEqual(classify_itr(capital_loss=True), 'ITR-2')
            with self.assertRaises(ValueError):
                calculate_tax(age=65, regime='new', stcg=1)
        def test_refund(self):
            r = calculate_tax(age=65, regime='new', other_income=100_000, tds=15_000)
            self.assertEqual(r['net_tax'], -15_000)
        def test_payment(self):
            r = calculate_tax(age=65, regime='old', other_income=600_000, tds=20_000, advance_tax=5_000)
            self.assertEqual(r['net_tax'], 6_200)
        def test_deductions_capped(self):
            r = calculate_tax(age=65, regime='old', fd_interest=10_000, eligible_80c=150_000, eligible_80d=50_000)
            self.assertEqual(r['total_income'], 0)
            self.assertEqual(r['chapter_via'], 10_000)
        def test_scope_and_validation(self):
            with self.assertRaises(ValueError):
                calculate_tax(age=65, regime='new', other_income=5_000_010)
            with self.assertRaises(ValueError):
                calculate_tax(age=59, regime='old')
            with self.assertRaises(ValueError):
                calculate_tax(age=65, regime='old', pension=-1)
        def test_format_rounding(self):
            self.assertEqual(rupees(1_275_000), '₹12,75,000.00')
            self.assertEqual(round_to_ten(15), 20)
            self.assertEqual(round_to_ten(-15), -20)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        sys.exit(0 if run_self_tests() else 1)
    main()
