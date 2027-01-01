"""Excel dosyasındaki kodların Türkçe ve İngilizce adları, İngilizce sayfa ve sütun başlıkları."""
from __future__ import annotations

FLAGS = {"active", "track_balance", "is_kasa", "is_family", "is_regular", "outside_budget", "is_cash", "prior_visible"}

_PRICE_SOURCES = {"elle": ("Elle", "Manual"), "son işlem": ("Son işlem", "Last trade"), "tefas": ("TEFAS", "TEFAS"),
                  "yahoo": ("Yahoo Finance", "Yahoo Finance"), "coingecko": ("CoinGecko", "CoinGecko")}
CODES = {
    "kind": {"nakit": ("Nakit", "Cash"), "banka": ("Banka hesabı", "Bank account"), "ortak": ("Ortak hesap", "Shared account"),
             "kredi_karti": ("Kredi kartı", "Credit card"), "birikim": ("Birikim / vadeli", "Savings / deposit"),
             "yatirim": ("Yatırım hesabı", "Investment account"), "card_late": ("Kart gecikme faizi", "Card late interest"),
             "term_deposit": ("Vadeli hesap faizi", "Term deposit interest")},
    "transaction_type": {"income": ("Gelir", "Income"), "expense": ("Gider", "Expense"), "transfer": ("Transfer", "Transfer")},
    "behavior": {"expense": ("Harcama", "Spending"), "donation": ("Bağış", "Donation"), "reserve": ("Birikim", "Savings"),
                 "investment_allocation": ("Yatırım payı", "Investment share"), "personal_goal": ("Kişisel hedef", "Personal goal"),
                 "income": ("Gelir", "Income")},
    "frequency": {"weekly": ("Her hafta", "Weekly"), "monthly": ("Her ay", "Monthly"), "yearly": ("Her yıl", "Yearly")},
    "asset_type": {"hisse": ("Hisse", "Stock"), "fon": ("Fon", "Fund"), "etf": ("ETF", "ETF"), "altin": ("Altın", "Gold"),
                   "doviz": ("Döviz", "Foreign currency"), "kripto": ("Kripto", "Crypto"), "tahvil": ("Tahvil / bono", "Bond / bill"),
                   "nakit": ("Nakit", "Cash"), "diger": ("Diğer", "Other")},
    "trade_type": {"buy": ("Alım", "Buy"), "sell": ("Satış", "Sell"), "dividend": ("Temettü / faiz", "Dividend / interest"),
                   "fee": ("Masraf", "Fee"), "bonus": ("Bedelsiz / bölünme", "Bonus shares / split"), "merge": ("Birleştirme", "Reverse split")},
    "posting_mode": {"manual": ("Elle", "Manual"), "automatic": ("Otomatik", "Automatic")},
    "valuation_problem": {"out_of_range": ("Değerleme sınır dışında", "Valuation out of range")},
    "source": _PRICE_SOURCES, "price_source": _PRICE_SOURCES,
}

SHEETS_EN = {
    "Bilgi": "About", "Aile": "Household", "Rol Adları": "Role Names", "Üyeler": "Members", "Üye Gelirleri": "Member Income",
    "Kasa Katkı Planı": "Fund Contribution Plan", "Hesaplar ve Kartlar": "Accounts and Cards", "Kategoriler": "Categories",
    "Üye Limitleri": "Member Limits", "Plan Yılları": "Plan Years", "Yıllık Oranlar": "Yearly Rates",
    "Tekrarlayan İşlemler": "Recurring Transactions", "İşlemler": "Transactions", "Yıl Kapanışları": "Year Closings",
    "Plan Oranları": "Plan Rates", "Plan Limitleri": "Plan Limits", "Enflasyon": "Inflation", "Yatırım Varlıkları": "Investment Assets",
    "Yatırım İşlemleri": "Investment Trades", "Varlık Fiyatları": "Asset Prices", "Döviz Kurları": "Exchange Rates",
    "Senaryolar": "Scenarios", "Senaryo Kuralları": "Scenario Rules", "Hedefler": "Goals", "Hedef Hareketleri": "Goal Entries",
    "Hesap Hareket Geçmişi": "Account Activity History", "Faiz Tahakkukları": "Interest Postings", "Faiz Kuralları": "Interest Rules",
    "Hesap Bakiyeleri": "Account Balances", "Kart Durumları": "Card Status", "Kart Dönemleri": "Card Periods", "Portföy Özeti": "Portfolio Summary",
}

SUFFIXES_EN = {" (tutar)": " (amount)", " (birim)": " (units)", " (hassas birim)": " (precise units)", " (%)": " (%)"}

HEADERS_EN = {
    "alan": "Field", "değer": "Value",
    "native_balance": "Local balance", "reporting_currency": "Reporting currency", "source_currency": "Source currency",
    "target_currency": "Target currency", "source_native": "Source local amount", "target_native": "Target local amount",
    "target_reporting": "Target reporting amount", "source_reporting_rate": "Source reporting rate",
    "target_reporting_rate": "Target reporting rate", "transfer_rate": "Transfer rate",
    "source_reporting_rate_date": "Source reporting rate date", "target_reporting_rate_date": "Target reporting rate date",
    "transfer_rate_date": "Transfer rate date", "valuation_rate_date": "Valuation rate date",
    "valuation_missing": "Valuation rate missing", "valuation_problem": "Valuation problem",
    "id": "ID", "name": "Name", "title": "Description", "note": "Note", "owner_name": "Household owner", "currency": "Currency",
    "role_id": "Role ID", "member_id": "Member ID", "owner_member_id": "Owner member ID", "account_id": "Account ID",
    "target_account_id": "Target account ID", "category_id": "Category ID", "saving_category_id": "Savings category ID",
    "target_category_id": "Target category ID", "asset_id": "Asset ID", "goal_id": "Goal ID", "scenario_id": "Scenario ID",
    "recurring_id": "Recurring ID", "transfer_id": "Transfer ID", "refund_of": "Refunded transaction ID", "category": "Category",
    "member_name": "Member", "account_name": "Account", "target_account_name": "Target account", "kind": "Type",
    "transaction_type": "Transaction type", "behavior": "Category type", "group_name": "Category group", "active": "Active",
    "created_at": "Created", "updated_at": "Updated", "inactive_from": "Inactive from", "closed_at": "Closed at",
    "completed_date": "Completion date", "effective_month": "Effective month", "transaction_date": "Transaction date",
    "opening_date": "Opening date", "price_date": "Price date", "trade_date": "Trade date", "rate_date": "Rate date",
    "entry_date": "Entry date", "target_date": "Target date", "next_date": "Next date", "end_date": "End date",
    "active_since": "Active since", "year": "Year", "limit_month": "Limit month", "sort_order": "Order", "frequency": "Frequency",
    "anchor_day": "Repeat day", "statement_day": "Statement day", "payment_day": "Payment day", "statement_date": "Statement date",
    "due_date": "Due date", "period_start": "Period start", "period_end": "Period end", "period_due_date": "Period due date",
    "track_balance": "Balance tracked", "is_kasa": "Family fund", "is_family": "Shared family", "is_regular": "Regular",
    "outside_budget": "Outside budget", "is_cash": "Cash asset", "split_group": "Split group",
    "installment_group": "Instalment group", "installment_no": "Instalment number", "installment_count": "Instalment count",
    "symbol": "Symbol", "asset_type": "Asset type", "trade_type": "Trade type", "source": "Source", "price_source": "Price source",
    "price_code": "Price code", "fx_date": "Exchange rate date", "stale": "Data outdated", "stale_price": "Price outdated",
    "stale_fx": "Exchange rate outdated", "trade_count": "Trade count", "monthly_income": "Monthly income",
    "kasa_expected": "Expected fund contribution", "kasa_expected_from": "Expected contribution from",
    "opening_balance": "Opening balance", "credit_limit": "Card limit", "amount": "Amount", "income": "Income",
    "allocated": "Allocated", "spent": "Spending", "leftover": "Left over", "transfer": "Transfer", "moved": "Moved", "rate": "Rate",
    "income_drop": "Income drop", "extra_income": "Extra income", "cut": "Cut", "target": "Target", "quantity": "Quantity",
    "price": "Price", "fee": "Fee", "fx_rate": "Exchange rate", "balance": "Balance", "statement": "Statement debt", "paid": "Paid",
    "remaining": "Remaining debt", "overdue": "Overdue debt", "used": "Limit used", "available": "Limit available",
    "period_spent": "Period spending", "cost": "Cost", "value": "Value", "unrealized": "Unrealized gain/loss",
    "realized": "Realized gain/loss", "fees": "Fees", "interest_rule": "Interest rule (JSON)", "effective_date": "Effective date",
    "prior_visible": "Earlier records visible", "transaction_id": "Transaction ID", "posted_date": "Posting date",
    "principal": "Principal", "posting_mode": "Posting method", "authorized_member_id": "Authorizing member ID",
    "authorized_date": "Authorization date", "annual_rate": "Annual rate", "day_basis": "Day basis", "withholding": "Withholding",
    "principal_days": "Principal-days (minor units × days)", "gross": "Gross interest", "net": "Net interest",
    "fingerprint": "Posting unique ID", "start_date": "Start date",
}

ABOUT_EN = {
    "Uygulama": "Application", "Dışa aktarım": "Exported at", "Aile para birimi": "Household currency", "Amaç": "Purpose",
    "Gizlilik": "Privacy", "Birimler": "Units", "Hassasiyet": "Precision", "Bağlar": "Links", "Döviz birimleri": "Currency units",
    "Mali analiz içindir; geri yükleme için JSON veya SQLite yedeği kullanın.":
        "For financial analysis; use a JSON or SQLite backup to restore.",
    "Bu dosya şifresizdir. PIN, parola, 2FA ve oturum bilgileri içermez.":
        "This file is not encrypted. It contains no PINs, passwords, two-factor or session data.",
    "Tutarlar kuruş değil para birimi, oranlar yüzde, miktarlar gerçek birimdir. Varlık fiyat para birimi Varlıklar sayfasındadır.":
        "Amounts are in currency units, not minor units; rates are percentages and quantities are actual units. Each asset's price currency is on the Investment Assets sheet.",
    "15 anlamlı basamaktan uzun sayılar kayıpsız metin olarak saklanır.":
        "Numbers with more than 15 significant digits are kept as exact text.",
    "Sayfalar arası ilişkiler ID sütunlarıyla kurulabilir; boş değerler boştur.":
        "Sheets can be linked by their ID columns; empty values are blank.",
    "İşlemler Tutar alanında kaynak rapor tutarı; yerel kaynak ve hedef tutarları kendi para birimleriyle ayrı. Hesap bakiyesi aile raporlama biriminde; yerel bakiye hesap biriminde. Eksik kur rapor tutarı boş bırakılır.":
        "On the Transactions sheet, Amount is the source reporting amount; local source and target amounts are separate, in their own currencies. Account balances use the household currency and local balances the account currency. Reporting amounts are blank when a rate is missing.",
}
