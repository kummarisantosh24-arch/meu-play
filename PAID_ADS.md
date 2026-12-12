# Paid ad campaign requests

Meu Tube currently accepts campaign requests from signed-in accounts. The fee
is a one-time ₹49 INR or $5 USD per request. There is no payment gateway, so an
advertiser must arrange payment separately. Requests remain pending until an
authorized reviewer checks the campaign and records a verified payment
reference. Reviewers may reject a request. Approval records acceptance only;
it does not run or display ads because ad placement is not implemented.

Medicine, products, apps, services, and other categories can be submitted.
Reviewers should check applicable laws, product authorization, and advertising
claims before accepting medicine campaigns. The request form accepts a
destination URL and ad description, not uploaded ad creative.

## Reviewer access

Set `MEUTUBE_AD_REVIEWER_EMAILS` in Render to a comma-separated list of
registered reviewer account email addresses. Reviewers sign in and open
`/ad-review`. Keep this variable restricted to trusted staff. Requests and
manual payment references are stored in the app database.

To offer real checkout or display ads, integrate a payment provider and build
ad-placement/delivery separately. Do not treat a campaign's `approved` status
as evidence that it is already live.
