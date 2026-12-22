"""
OpenID Connect login (Authorization Code flow + PKCE) for Flowcase.
 
Enabled only when FLOWCASE_OIDC_ISSUER, FLOWCASE_OIDC_CLIENT_ID and
FLOWCASE_OIDC_CLIENT_SECRET are set. Local accounts keep working alongside it.
 
Environment variables:
	FLOWCASE_OIDC_ISSUER          Issuer URL, e.g. https://auth.example.com/application/o/flowcase/
	                              (the discovery document is read from <issuer>/.well-known/openid-configuration)
	FLOWCASE_OIDC_CLIENT_ID       Client ID registered at the identity provider
	FLOWCASE_OIDC_CLIENT_SECRET   Client secret
	FLOWCASE_OIDC_SCOPES          Optional, default "openid profile email"
	FLOWCASE_OIDC_USERNAME_CLAIM  Optional, default "preferred_username"
	FLOWCASE_OIDC_REDIRECT_URI    Optional, force the callback URL (useful behind several proxies),
	                              e.g. https://flowcase.example.com/auth/oidc/callback
	FLOWCASE_OIDC_BUTTON_LABEL    Optional, default "Sign in with SSO"
	FLOWCASE_OIDC_AUTO_REDIRECT   Optional, "true" sends users straight to the identity provider;
	                              local accounts then log in at /login/local
	FLOWCASE_OIDC_CA_BUNDLE       Optional, path to a PEM file with the CA that signed the identity
	                              provider's certificate (e.g. an internal or cert-manager CA)
	FLOWCASE_OIDC_VERIFY_SSL      Optional, "false" disables TLS verification towards the identity
	                              provider. For tests only: the connection can then be intercepted.
"""
import os
import re
from flask import Blueprint, redirect, url_for, session, current_app
from flask_login import login_user
from sqlalchemy.sql import func
from authlib.integrations.flask_client import OAuth
from models.user import User
from utils.logger import log
 
oidc_bp = Blueprint('oidc', __name__)
oauth = OAuth()
 
_USERNAME_RE = re.compile(r'^[a-z0-9._@-]{1,80}$')
 
 
def oidc_enabled() -> bool:
	return all(os.environ.get(k) for k in (
		'FLOWCASE_OIDC_ISSUER', 'FLOWCASE_OIDC_CLIENT_ID', 'FLOWCASE_OIDC_CLIENT_SECRET'))
 
 
def _tls_verify(app):
	"""TLS verification setting for calls to the identity provider (requests' 'verify' option)."""
	if os.environ.get('FLOWCASE_OIDC_VERIFY_SSL', 'true').lower() in ('0', 'false', 'no'):
		app.logger.warning("OIDC: TLS verification towards the identity provider is DISABLED")
		return False
	if os.environ.get('REQUESTS_CA_BUNDLE') or os.environ.get('CURL_CA_BUNDLE'):
		# requests lets these variables take precedence over the per-session setting below
		app.logger.warning("OIDC: REQUESTS_CA_BUNDLE/CURL_CA_BUNDLE is set and overrides FLOWCASE_OIDC_CA_BUNDLE")
	ca_bundle = os.environ.get('FLOWCASE_OIDC_CA_BUNDLE')
	if ca_bundle:
		if not os.path.isfile(ca_bundle):
			raise RuntimeError(f"FLOWCASE_OIDC_CA_BUNDLE points to a missing file: {ca_bundle}")
		return ca_bundle
	return True
 
 
def init_oidc(app):
	"""Register the OIDC client and blueprint. Does nothing if OIDC is not configured."""
 
	@app.context_processor
	def inject_oidc():
		return {
			'oidc_enabled': oidc_enabled(),
			'oidc_button_label': os.environ.get('FLOWCASE_OIDC_BUTTON_LABEL', 'Sign in with SSO'),
		}
 
	if not oidc_enabled():
		return
 
	issuer = os.environ['FLOWCASE_OIDC_ISSUER'].rstrip('/')
	oauth.init_app(app)
	oauth.register(
		name='oidc',
		client_id=os.environ['FLOWCASE_OIDC_CLIENT_ID'],
		client_secret=os.environ['FLOWCASE_OIDC_CLIENT_SECRET'],
		server_metadata_url=f"{issuer}/.well-known/openid-configuration",
		client_kwargs={
			'scope': os.environ.get('FLOWCASE_OIDC_SCOPES', 'openid profile email'),
			'code_challenge_method': 'S256',  # PKCE
			'verify': _tls_verify(app),       # used for discovery, token, JWKS and userinfo calls
		},
	)
	app.register_blueprint(oidc_bp, url_prefix='/auth/oidc')
	app.logger.info("OIDC login enabled (issuer: %s)", issuer)  # utils.logger needs an app context
 
 
def oidc_auto_redirect() -> bool:
	"""FLOWCASE_OIDC_AUTO_REDIRECT=true: the login page sends users straight to the identity provider."""
	return os.environ.get('FLOWCASE_OIDC_AUTO_REDIRECT', 'false').lower() in ('1', 'true', 'yes')
 
 
def _redirect_uri():
	return os.environ.get('FLOWCASE_OIDC_REDIRECT_URI') or url_for('oidc.callback', _external=True)
 
 
@oidc_bp.route('/login')
def login():
	return oauth.oidc.authorize_redirect(_redirect_uri())
 
 
@oidc_bp.route('/callback')
def callback():
	# Imported here to avoid a circular import with routes.auth
	from routes.auth import create_external_user
 
	try:
		# Checks state, exchanges the code, validates the ID token (signature, issuer, audience, nonce)
		token = oauth.oidc.authorize_access_token()
	except Exception as e:
		log("WARNING", f"OIDC login failed: {e}")
		session['error'] = "Single sign-on failed, please try again."
		return redirect(url_for('auth.index'))
 
	claims = token.get('userinfo') or oauth.oidc.userinfo(token=token)
	claim_name = os.environ.get('FLOWCASE_OIDC_USERNAME_CLAIM', 'preferred_username')
	username = (claims.get(claim_name) or '').strip().lower()
 
	if not _USERNAME_RE.match(username):
		log("WARNING", f"OIDC login refused: claim '{claim_name}' is missing or invalid ({username!r})")
		session['error'] = "Your identity provider did not send a usable username."
		return redirect(url_for('auth.index'))
 
	user = User.query.filter(func.lower(User.username) == username).first()
	if user and user.usertype != "External":
		# Never let an SSO identity take over a local account (e.g. the local admin)
		log("WARNING", f"OIDC login refused for {username}: a local account with this name already exists")
		session['error'] = "A local account already uses this username."
		return redirect(url_for('auth.index'))
 
	if not user:
		user = create_external_user(username)
 
	login_user(user)
	# Kept for RP-initiated logout at the identity provider
	session['oidc_id_token'] = token.get('id_token')
	log("INFO", f"User {user.username} logged in via OIDC")
	return redirect(url_for('auth.dashboard'))
 
 
def oidc_logout_url(post_logout_redirect: str):
	"""URL that ends the session at the identity provider, or None if not available."""
	id_token = session.pop('oidc_id_token', None)
	if not oidc_enabled() or not id_token:
		return None
	try:
		end_session = oauth.oidc.load_server_metadata().get('end_session_endpoint')
	except Exception as e:
		current_app.logger.warning("OIDC metadata unavailable for logout: %s", e)
		return None
	if not end_session:
		return None
	from urllib.parse import urlencode
	return f"{end_session}?{urlencode({'id_token_hint': id_token, 'post_logout_redirect_uri': post_logout_redirect})}"
