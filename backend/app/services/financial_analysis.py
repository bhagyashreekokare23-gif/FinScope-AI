
import math


def safe_number(value):
    """Convert a value to a finite float, or return None."""
    if value is None or isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if not math.isfinite(number):
        return None

    return number


def safe_divide(numerator, denominator):
    """Safely calculate a ratio."""
    numerator = safe_number(numerator)
    denominator = safe_number(denominator)

    if numerator is None or denominator in (None, 0):
        return None

    return numerator / denominator


def percentage(value):
    """Convert a decimal ratio into a percentage."""
    if value is None:
        return None

    return round(value * 100, 2)


def _balance(row, key):
    """Return a nonnegative balance, preserving actual zeros."""
    value = safe_number(row.get(key))
    return value if value is not None and value >= 0 else None


def _growth(now, prior):
    """Percentage change between the supplied periods, with a positive base."""
    if now is None or prior is None or prior <= 0:
        return None
    return percentage(safe_divide(now - prior, prior))


def calculate_banking_indicators(current, previous):
    """All outputs are percentages. Use matching scope, currency and scale."""
    deposits = _balance(current, "deposits")
    advances = _balance(current, "advances")
    assets = _balance(current, "total_assets")
    prior_assets = _balance(previous, "total_assets")
    profit = safe_number(current.get("net_profit"))

    # Two year-end balances approximate average assets for the period.
    average_assets = None
    if assets and prior_assets:
        average_assets = (assets + prior_assets) / 2

    return {
        "credit_to_deposit_ratio": percentage(safe_divide(advances, deposits)),
        "deposit_growth": _growth(deposits, _balance(previous, "deposits")),
        "advances_growth": _growth(advances, _balance(previous, "advances")),
        "asset_growth": _growth(assets, prior_assets) if assets else None,
        "return_on_assets": percentage(safe_divide(profit, average_assets)),
        "net_profit_growth": _growth(profit, safe_number(previous.get("net_profit"))),
    }


def _average_balance_return(profit, opening, closing):
    """Use the simple average of positive opening and closing balances."""
    if opening is None or closing is None or opening <= 0 or closing <= 0:
        return None
    return percentage(safe_divide(profit, opening / 2 + closing / 2))


def _general_returns(current, previous, statement_scope):
    profit = safe_number(current.get("net_profit"))
    # Parent equity must be paired with parent profit, excluding minority interests.
    owner_profit = (profit if statement_scope == "standalone" else
                    safe_number(current.get("profit_attributable_to_shareholders")))
    assets = _balance(current, "total_assets")
    prior_assets = _balance(previous, "total_assets")
    return {
        "return_on_equity": _average_balance_return(
            owner_profit, _balance(previous, "shareholders_equity"),
            _balance(current, "shareholders_equity")),
        "return_on_assets": _average_balance_return(profit, prior_assets, assets),
        "net_profit_growth": _growth(profit, safe_number(previous.get("net_profit"))),
        "asset_growth": _growth(assets, prior_assets) if assets else None,
        "operating_cash_flow_growth": _growth(
            safe_number(current.get("operating_cash_flow")),
            safe_number(previous.get("operating_cash_flow"))),
    }


def calculate_indicators(current, previous, *, statement_scope=None):
    """
    Calculate core and applicable banking indicators using financial
    figures from two consecutive financial years.

    Missing source values remain unavailable.
    """

    current_revenue = safe_number(current.get("revenue"))
    previous_revenue = safe_number(previous.get("revenue"))

    current_net_profit = safe_number(current.get("net_profit"))
    current_operating_profit = safe_number(
        current.get("operating_profit")
    )

    current_assets = safe_number(current.get("current_assets"))
    current_liabilities = safe_number(
        current.get("current_liabilities")
    )

    current_debt = safe_number(current.get("total_debt"))
    current_equity = safe_number(
        current.get("shareholders_equity")
    )

    current_cash_flow = safe_number(
        current.get("operating_cash_flow")
    )

    # Revenue growth requires a positive previous-year revenue.
    revenue_difference = None

    if current_revenue is not None and previous_revenue is not None:
        revenue_difference = current_revenue - previous_revenue

    revenue_growth = None

    if previous_revenue is not None and previous_revenue > 0:
        revenue_growth = percentage(
            safe_divide(revenue_difference, previous_revenue)
        )

    # Calculate ratios only when their denominators are positive.
    net_profit_margin = None
    if current_revenue is not None and current_revenue > 0:
        net_profit_margin = percentage(
            safe_divide(current_net_profit, current_revenue)
        )

    operating_profit_margin = None
    if current_revenue is not None and current_revenue > 0:
        operating_profit_margin = percentage(
            safe_divide(
                current_operating_profit,
                current_revenue
            )
        )

    current_ratio = None
    if current_liabilities is not None and current_liabilities > 0:
        ratio = safe_divide(current_assets, current_liabilities)
        if ratio is not None:
            current_ratio = round(ratio, 2)

    debt_to_equity_ratio = None
    if current_equity is not None and current_equity > 0:
        ratio = safe_divide(current_debt, current_equity)
        if ratio is not None:
            debt_to_equity_ratio = round(ratio, 2)

    operating_cash_flow_ratio = None
    if current_liabilities is not None and current_liabilities > 0:
        ratio = safe_divide(
            current_cash_flow,
            current_liabilities
        )
        if ratio is not None:
            operating_cash_flow_ratio = round(ratio, 2)

    indicators = {
        "revenue_growth": revenue_growth,
        "net_profit_margin": net_profit_margin,
        "operating_profit_margin": operating_profit_margin,
        "current_ratio": current_ratio,
        "debt_to_equity_ratio": debt_to_equity_ratio,
        "operating_cash_flow_ratio": operating_cash_flow_ratio
    }


    # Keep the banking calculations and response keys unchanged.
    if any(row.get(key) is not None for row in (current, previous)
           for key in ("deposits", "advances")):
        indicators.update(calculate_banking_indicators(current, previous))
    else:
        indicators.update(_general_returns(current, previous, statement_scope))
    return indicators


def banking_risk_checks(current, previous):
    """Review changes between the supplied periods, without regulatory cutoffs."""
    checks = []
    deposits = _balance(current, "deposits")
    prior = _balance(previous, "deposits")
    if deposits is None or not prior:
        status = "insufficient_data"
        detail = "Current deposits and a positive prior deposit balance are required."
    else:
        status = "warning" if deposits < prior else "normal"
        detail = f"Deposits changed by {_growth(deposits, prior):+.2f}%."
        if status == "warning":
            detail += " Review the reasons for the decline and any replacement funding."
    checks.append({"risk": "Deposit decline", "status": status, "observation": detail})

    # For bank statements the extractor maps the Borrowings row to total_debt.
    for title, numerator, denominator, review in (
        ("Rising advances-to-deposits ratio", "advances", "deposits",
         "Review how the increase was funded."),
        ("Rising borrowings-to-assets ratio", "total_debt", "total_assets",
         "Review changes in borrowing costs and maturities."),
    ):
        ratios = [
            safe_divide(_balance(row, numerator), _balance(row, denominator))
            for row in (previous, current)
        ]
        before, after = ratios
        if before is None or after is None:
            status = "insufficient_data"
            detail = "Both periods need valid balances and positive denominators."
        else:
            # Compare before rounding. The warning indicates a change for review.
            status = "warning" if after > before else "normal"
            detail = f"Previous period {before:.2%}, current period {after:.2%}."
            if status == "warning":
                detail += " " + review
        checks.append({"risk": title, "status": status, "observation": detail})
    return checks


def perform_risk_checks(current, previous, indicators):
    """
    Perform four rule-based financial risk checks.

    These checks identify potential warning signals.
    They do not independently establish financial distress.
    """

    risks = []

    # 1. Revenue decline
    current_revenue = safe_number(current.get("revenue"))
    previous_revenue = safe_number(previous.get("revenue"))

    if current_revenue is None or previous_revenue is None:
        risks.append({
            "risk": "Revenue Decline",
            "status": "insufficient_data",
            "observation": "Revenue data for both years is required."
        })

    elif current_revenue < previous_revenue:
        risks.append({
            "risk": "Revenue Decline",
            "status": "warning",
            "observation": (
                "Revenue decreased compared with the previous year."
            )
        })

    else:
        risks.append({
            "risk": "Revenue Decline",
            "status": "normal",
            "observation": (
                "No year-on-year revenue decline detected."
            )
        })

    # 2. Profitability deterioration
    current_profit = safe_number(current.get("net_profit"))
    previous_profit = safe_number(previous.get("net_profit"))

    current_revenue = safe_number(current.get("revenue"))
    previous_revenue = safe_number(previous.get("revenue"))

    current_margin = safe_divide(
        current_profit,
        current_revenue
    )

    previous_margin = safe_divide(
        previous_profit,
        previous_revenue
    )

    if current_margin is None or previous_margin is None:
        risks.append({
            "risk": "Profitability Deterioration",
            "status": "insufficient_data",
            "observation": (
                "Net profit and revenue data for both years "
                "is required."
            )
        })

    elif current_margin < previous_margin:
        risks.append({
            "risk": "Profitability Deterioration",
            "status": "warning",
            "observation": (
                "Net profit margin decreased compared "
                "with the previous year."
            )
        })

    else:
        risks.append({
            "risk": "Profitability Deterioration",
            "status": "normal",
            "observation": "Net profit margin did not decrease."
        })

    # Retain the income and margin checks, then use bank-specific checks
    # instead of the generic leverage and current-liability checks.
    if "credit_to_deposit_ratio" in indicators:
        risks[0]["risk"] = "Total income decline"
        risks[0]["observation"] = risks[0]["observation"].replace(
            "Revenue", "Total income"
        ).replace("revenue", "total income")
        return risks + banking_risk_checks(current, previous)

    # 3. Rising leverage
    current_debt = safe_number(current.get("total_debt"))
    previous_debt = safe_number(previous.get("total_debt"))

    current_equity = safe_number(
        current.get("shareholders_equity")
    )
    previous_equity = safe_number(
        previous.get("shareholders_equity")
    )

    current_leverage = safe_divide(
        current_debt,
        current_equity
    )

    previous_leverage = safe_divide(
        previous_debt,
        previous_equity
    )

    if (
        current_leverage is None
        or previous_leverage is None
        or current_equity <= 0
        or previous_equity <= 0
    ):
        risks.append({
            "risk": "Rising Leverage",
            "status": "insufficient_data",
            "observation": (
                "Valid debt and positive equity data "
                "for both years is required."
            )
        })

    elif current_leverage > previous_leverage:
        risks.append({
            "risk": "Rising Leverage",
            "status": "warning",
            "observation": (
                "Debt-to-equity ratio increased "
                "compared with the previous year."
            )
        })

    else:
        risks.append({
            "risk": "Rising Leverage",
            "status": "normal",
            "observation": (
                "Debt-to-equity ratio did not increase."
            )
        })

    # 4. Cash-flow weakness
    operating_cash_flow = safe_number(
        current.get("operating_cash_flow")
    )

    cash_flow_ratio = indicators.get(
        "operating_cash_flow_ratio"
    )

    if operating_cash_flow is None or cash_flow_ratio is None:
        risks.append({
            "risk": "Cash-Flow Weakness",
            "status": "insufficient_data",
            "observation": (
                "Operating cash flow and positive "
                "current liabilities are required."
            )
        })

    elif operating_cash_flow < 0 or cash_flow_ratio < 1:
        risks.append({
            "risk": "Cash-Flow Weakness",
            "status": "warning",
            "observation": (
                "Operating cash flow is negative or "
                "below current liabilities."
            )
        })

    else:
        risks.append({
            "risk": "Cash-Flow Weakness",
            "status": "normal",
            "observation": (
                "Operating cash flow covers current liabilities."
            )
        })

    return risks


def analyze_financial_data(current, previous, *, statement_scope=None):
    """Calculate financial indicators and perform risk checks."""

    indicators = calculate_indicators(current, previous, statement_scope=statement_scope)

    risks = perform_risk_checks(
        current,
        previous,
        indicators
    )

    return {
        "indicators": indicators,
        "risk_checks": risks,
        "risk_summary": {
            "warnings": sum(
                1 for risk in risks
                if risk["status"] == "warning"
            ),
            "normal": sum(
                1 for risk in risks
                if risk["status"] == "normal"
            ),
            "insufficient_data": sum(
                1 for risk in risks
                if risk["status"] == "insufficient_data"
            )
        }
    }
