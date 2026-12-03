"""Reference content on the four financing contracts (akad), and the Shariah-review
checklist generated for an application.

This is an orientation summary for a financing officer, written for a portfolio
prototype. The authoritative sources are the DSN-MUI fatwas cited, the bank's
own policies, and the bank's Shariah Supervisory Board (DPS). The app never
decides Shariah compliance: it only lists what qualified personnel should check.
"""

DISCLAIMER = ("Orientation summary only. The authoritative references are the DSN-MUI fatwas cited and the "
              "bank's internal policies. Shariah compliance is determined by qualified Shariah personnel "
              "and the Shariah Supervisory Board (DPS), not by this application.")

LATE_PAYMENT = ("Late payment: under Fatwa DSN-MUI No. 17/DSN-MUI/IX/2000, a fine may only be imposed on a "
                "customer who is able to pay but deliberately delays; a customer unable to pay due to force "
                "majeure may not be fined, and fine proceeds go to a social fund, not bank income.")

AKAD_GUIDE = {
    "Murabahah": {
        "type": "Sale (jual beli)",
        "fatwa": "Fatwa DSN-MUI No. 04/DSN-MUI/IV/2000 on Murabahah",
        "how": "The bank buys a specific asset and sells it to the customer at cost plus an agreed margin. "
               "The customer pays the sale price in instalments.",
        "bank_return": "A margin fixed in the sale price when the contract is signed.",
        "loss": "The customer owes the agreed price regardless of business results. "
                "The bank carries credit risk on the instalments.",
        "bank_risk": "Customer cannot pay the instalments (credit risk); asset risk while the bank owns the asset.",
        "fits": "Buying a specific asset: vehicles, machines, equipment, inventory for a defined purchase.",
        "requirements": [
            "The asset must be specific, identifiable and permissible.",
            "The bank discloses the cost of the asset and the margin to the customer.",
            "If the bank appoints the customer as its agent (wakalah) to buy from a supplier, the Murabahah "
            "sale must be made after the asset has, in principle, become the bank's property.",
            "The sale price, including margin, is fixed in the contract.",
        ],
        "checklist": [
            "Asset identified: type, specification, supplier quotation or invoice.",
            "Sequence documented: bank acquires the asset (directly or via wakalah) before the Murabahah sale.",
            "Wakalah agreement in place if the customer purchases on the bank's behalf.",
            "Total sale price and margin stated in the contract and not changeable afterwards.",
            "Purpose is the purchase of that asset, not general cash or working capital.",
            "Late-payment clause consistent with Fatwa No. 17/DSN-MUI/IX/2000.",
        ],
    },
    "Ijarah": {
        "type": "Lease (sewa)",
        "fatwa": "Fatwa DSN-MUI No. 09/DSN-MUI/IV/2000 on Ijarah; No. 27/DSN-MUI/III/2002 on Ijarah "
                 "Muntahiyah bit Tamlik (IMBT, lease ending in ownership)",
        "how": "The bank provides the use of a specific asset for an agreed period in return for a rental fee (ujrah).",
        "bank_return": "Rental fee (ujrah) for the period of use.",
        "loss": "The customer pays rent for the use of the asset; ownership risk of the asset stays with the bank as lessor.",
        "bank_risk": "Rent not paid (credit risk); ownership and residual-value risk on the asset.",
        "fits": "Using equipment, vehicles or property without buying it outright, or with ownership at the end (IMBT).",
        "requirements": [
            "The asset and the benefit (manfaat) from it must be specific, usable and permissible.",
            "The rental fee, period and payment schedule are agreed in the contract.",
            "IMBT: the lease (ijarah) is carried out first; transfer of ownership, by sale or gift, can only "
            "happen after the lease period ends.",
            "IMBT: the promise to transfer ownership is agreed when the ijarah contract is signed, and each "
            "party's rights and obligations are stated in the contract.",
        ],
        "checklist": [
            "Asset exists, is identified, and is owned or controlled by the bank before the lease starts.",
            "Rent amount, period and schedule set out in the contract.",
            "Responsibilities for maintenance and insurance of the asset are defined.",
            "If IMBT: transfer of ownership is a separate step after the lease ends, as in Fatwa No. 27/DSN-MUI/III/2002.",
            "Late-payment clause consistent with Fatwa No. 17/DSN-MUI/IX/2000.",
        ],
    },
    "Musyarakah": {
        "type": "Partnership (kemitraan)",
        "fatwa": "Fatwa DSN-MUI No. 08/DSN-MUI/IV/2000 on Musyarakah financing",
        "how": "The bank and the customer both contribute capital to a business or project. "
               "Profit is shared by an agreed ratio (nisbah); losses are shared in proportion to capital.",
        "bank_return": "A share of the actual profit, by the agreed ratio. Not a fixed amount.",
        "loss": "Shared by the partners in proportion to each party's capital contribution.",
        "bank_risk": "Business risk: the bank's return depends on the profit the business actually earns and reports.",
        "fits": "Working capital or project financing where both parties put in capital.",
        "requirements": [
            "Each party's capital contribution is defined.",
            "The profit-sharing ratio is agreed in advance as a proportion of profit, not a fixed sum or a "
            "percentage of capital.",
            "Losses are borne in proportion to capital contributions.",
            "Neither party is guaranteed a fixed return.",
        ],
        "checklist": [
            "Capital contributions of bank and customer documented.",
            "Nisbah stated as a ratio of profit; no clause guaranteeing a fixed return.",
            "Loss-sharing in proportion to capital stated in the contract.",
            "Basis for projected profit reviewed (see Projections and Risk review).",
            "Profit reporting frequency and the bank's right to inspect books agreed.",
        ],
    },
    "Mudharabah": {
        "type": "Profit-sharing investment (bagi hasil)",
        "fatwa": "Fatwa DSN-MUI No. 07/DSN-MUI/IV/2000 on Mudharabah financing",
        "how": "The bank provides the capital (shahibul maal) and the customer manages the business (mudharib). "
               "Profit is shared by an agreed ratio.",
        "bank_return": "A share of the actual profit, by the agreed ratio. Not a fixed amount.",
        "loss": "Financial loss is borne by the bank as capital provider, unless it results from the manager's "
                "misconduct, negligence or breach of the agreement.",
        "bank_risk": "Highest of the four for the bank: full capital at risk, depends on the manager's honesty and reporting.",
        "fits": "Businesses with a strong, transparent manager and reliable reporting; used less often for SME financing.",
        "requirements": [
            "Capital provided by the bank is defined.",
            "The profit-sharing ratio is agreed in advance as a proportion of profit.",
            "The manager runs the business; conditions that count as misconduct or negligence are defined.",
            "Neither party is guaranteed a fixed return.",
        ],
        "checklist": [
            "Business plan and use of capital documented.",
            "Nisbah stated as a ratio of profit; no clause guaranteeing a fixed return.",
            "Misconduct / negligence conditions defined in the contract.",
            "Reporting and audit arrangements agreed, given the bank bears the capital loss.",
            "Basis for projected profit reviewed (see Projections and Risk review).",
        ],
    },
}

COMPARISON_ROWS = [
    ("Type", "type"), ("How it works", "how"), ("Bank's return", "bank_return"),
    ("Who bears a business loss", "loss"), ("Main risk for the bank", "bank_risk"),
    ("Typical use", "fits"), ("Main reference", "fatwa"),
]


def shariah_referral(application: dict, contract_flags: list) -> dict:
    """What qualified Shariah personnel should check for this application.
    Returns the contract guide entry, the checklist, and any contract flags raised."""
    guide = AKAD_GUIDE[application["akad"]]
    return {
        "akad": application["akad"],
        "fatwa": guide["fatwa"],
        "checklist": guide["checklist"],
        "flags": [f for f in contract_flags if f.category == "Contract / Shariah review"],
        "note": DISCLAIMER,
    }
