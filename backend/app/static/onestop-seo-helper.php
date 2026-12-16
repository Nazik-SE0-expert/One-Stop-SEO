<?php
/**
 * Plugin Name: One-Stop SEO Helper
 * Description: Lets One-Stop SEO connect on hosts that remove the login header, save SEO titles and meta descriptions (Yoast SEO, Rank Math) through the WordPress REST API after you approve a change, and shows whether the login reaches WordPress. It adds no tracking and sends no data anywhere.
 * Version: 1.1.0
 * Requires at least: 5.6
 * Requires PHP: 7.4
 * License: GPL-2.0-or-later
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

/**
 * SEO plugin fields that One-Stop SEO may change. Yoast SEO and Rank Math do not expose these to the REST API, so
 * they are registered here. Only a logged-in user who may edit that particular page or post can change them.
 */
function onestop_seo_helper_register_meta() {
	$keys = array( '_yoast_wpseo_metadesc', '_yoast_wpseo_title', 'rank_math_description', 'rank_math_title' );
	foreach ( array( 'post', 'page' ) as $post_type ) {
		foreach ( $keys as $key ) {
			register_post_meta(
				$post_type,
				$key,
				array(
					'type'              => 'string',
					'single'            => true,
					'show_in_rest'      => true,
					'sanitize_callback' => 'sanitize_text_field',
					'auth_callback'     => function ( $allowed, $meta_key, $object_id ) {
						return current_user_can( 'edit_post', $object_id );
					},
				)
			);
		}
	}
}
add_action( 'init', 'onestop_seo_helper_register_meta' );

/**
 * Login header fixes, in order: the standard Authorization header; REDIRECT_HTTP_AUTHORIZATION (some Apache/CGI
 * hosts); then One-Stop SEO's own X-OneStop-Authorization header, which hosts do not remove.
 */
$onestop_seo_auth_via = '';
if ( ! empty( $_SERVER['HTTP_AUTHORIZATION'] ) || ! empty( $_SERVER['PHP_AUTH_USER'] ) ) {
	$onestop_seo_auth_via = 'authorization';
} elseif ( ! empty( $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ) ) {
	$_SERVER['HTTP_AUTHORIZATION'] = $_SERVER['REDIRECT_HTTP_AUTHORIZATION'];
	$onestop_seo_auth_via = 'redirect_authorization';
} elseif ( ! empty( $_SERVER['HTTP_X_ONESTOP_AUTHORIZATION'] ) && 0 === stripos( $_SERVER['HTTP_X_ONESTOP_AUTHORIZATION'], 'Basic ' ) ) {
	/*
	 * Many shared hosts remove the standard Authorization header before PHP sees it. One-Stop SEO sends the same
	 * Basic credentials (username + application password, over https only) in this second header too. They are
	 * put where WordPress looks for them; WordPress then checks the application password exactly as usual, so
	 * this grants nothing that the Authorization header would not.
	 */
	$onestop_seo_decoded = base64_decode( substr( $_SERVER['HTTP_X_ONESTOP_AUTHORIZATION'], 6 ), true );
	if ( false !== $onestop_seo_decoded && false !== strpos( $onestop_seo_decoded, ':' ) ) {
		list( $onestop_seo_user, $onestop_seo_pass ) = explode( ':', $onestop_seo_decoded, 2 );
		$_SERVER['HTTP_AUTHORIZATION'] = $_SERVER['HTTP_X_ONESTOP_AUTHORIZATION'];
		$_SERVER['PHP_AUTH_USER']      = $onestop_seo_user;
		$_SERVER['PHP_AUTH_PW']        = $onestop_seo_pass;
		$onestop_seo_auth_via          = 'x_onestop_authorization';
	}
	unset( $onestop_seo_decoded, $onestop_seo_user, $onestop_seo_pass );
}
$GLOBALS['onestop_seo_auth_via'] = $onestop_seo_auth_via; // the plugin file may be loaded inside a function (e.g. on activation)

/**
 * GET /wp-json/onestop-seo/v1/status - the plugin version and whether THIS request's login header reached PHP.
 * It reveals nothing else about the site or its users.
 */
function onestop_seo_helper_routes() {
	register_rest_route(
		'onestop-seo/v1',
		'/status',
		array(
			'methods'             => 'GET',
			'permission_callback' => '__return_true',
			'callback'            => function () {
				return array(
					'plugin'                  => 'onestop-seo-helper',
					'version'                 => '1.1.0',
					'authorization_received'  => ! empty( $_SERVER['HTTP_AUTHORIZATION'] ) || ! empty( $_SERVER['PHP_AUTH_USER'] ),
					'received_via'            => isset( $GLOBALS['onestop_seo_auth_via'] ) ? $GLOBALS['onestop_seo_auth_via'] : '',
				);
			},
		)
	);
}
add_action( 'rest_api_init', 'onestop_seo_helper_routes' );
